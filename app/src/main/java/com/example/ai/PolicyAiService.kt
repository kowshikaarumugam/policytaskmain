package com.example.ai

import android.util.Log
import com.example.data.EvalResult
import com.example.data.GoldenEval
import com.example.data.PolicyAnswerResult
import com.example.data.PolicyDoc
import com.example.data.RiskLevel
import com.example.data.SupportTicket
import com.example.data.TicketCategory
import com.example.data.TicketPriority
import com.example.data.TriageResult
import com.google.firebase.Firebase
import com.google.firebase.ai.GenerativeModel
import com.google.firebase.ai.ai
import com.google.firebase.ai.type.QuotaExceededException
import com.google.firebase.ai.type.RequestTimeoutException
import com.google.firebase.ai.type.Schema
import com.google.firebase.ai.type.ServerException
import com.google.firebase.ai.type.ThinkingLevel
import com.google.firebase.ai.type.content
import com.google.firebase.ai.type.generationConfig
import com.google.firebase.ai.type.thinkingConfig
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withTimeout
import org.json.JSONObject

private const val TAG = "PolicyAiService"
private const val PRIMARY_TIMEOUT_MS = 25_000L
private const val FALLBACK_TIMEOUT_MS = 35_000L

private val TRANSIENT_HTTP_STATUS_REGEX = Regex("\\b(?:429|503|504)\\b")
private val NON_TRANSIENT_HTTP_STATUS_REGEX = Regex("\\b(?:400|401|403)\\b")
private val TRANSIENT_SERVER_ERROR_PHRASES = listOf(
    "unavailable",
    "overloaded",
    "high demand",
    "resource exhausted",
    "resource_exhausted",
    "quota",
    "rate limit",
    "too many requests",
    "deadline exceeded",
)

class PolicyAiService {

    private fun buildQaModel(modelName: String, level: ThinkingLevel): GenerativeModel =
        Firebase.ai.generativeModel(
            modelName = modelName,
            generationConfig = generationConfig {
                thinkingConfig = thinkingConfig {
                    thinkingLevel = level
                }
            },
            systemInstruction = content {
                text(
                    "You are PolicyDesk AI, a precise enterprise policy governance assistant. " +
                        "Answer questions strictly grounded in the provided Policy Documents. " +
                        "Whenever you rely on a policy document, cite its exact title in square brackets like [Policy Title]. " +
                        "If no policy document covers the question, clearly state that it is not covered in the current policy library and suggest what policy needs to be added."
                )
            }
        )

    private val qaPrimaryModel by lazy {
        buildQaModel("gemini-4-hydrogen", ThinkingLevel.LOW)
    }

    private val qaFallbackModel by lazy {
        buildQaModel("gemini-3.5-flash-lite", ThinkingLevel.MINIMAL)
    }

    private val triageSchema = Schema.obj(
        properties = mapOf(
            "category" to Schema.enumeration(
                values = listOf("BILLING", "ACCESS", "COMPLIANCE", "GENERAL"),
                description = "Best matching support ticket category"
            ),
            "priority" to Schema.enumeration(
                values = listOf("LOW", "MEDIUM", "HIGH", "URGENT"),
                description = "Recommended triage priority"
            ),
            "summary" to Schema.string(
                description = "Concise 1-2 sentence triage summary citing relevant policy rules"
            ),
            "suggestedReply" to Schema.string(
                description = "Polite, policy-grounded response draft for the requester"
            ),
            "requiresApproval" to Schema.boolean(
                description = "True if policy rules require human sign-off (e.g., refund exception, PII/production access, or compliance waiver)"
            ),
            "proposedActionTitle" to Schema.string(
                description = "Short action title for human approver if requiresApproval is true, or empty string if false"
            ),
            "riskLevel" to Schema.enumeration(
                values = listOf("MEDIUM", "HIGH", "CRITICAL"),
                description = "Risk level if human approval is required"
            )
        )
    )

    private fun buildTriageModel(modelName: String, level: ThinkingLevel): GenerativeModel =
        Firebase.ai.generativeModel(
            modelName = modelName,
            generationConfig = generationConfig {
                responseMimeType = "application/json"
                responseSchema = triageSchema
                maxOutputTokens = 4096
                thinkingConfig = thinkingConfig {
                    thinkingLevel = level
                }
            },
            systemInstruction = content {
                text(
                    "You are PolicyDesk Triage Engine. Analyze the support ticket against the provided company policies. " +
                        "Flag requiresApproval=true whenever a request asks for an exception, refund over limits, privileged/PII access, or security/compliance waiver."
                )
            }
        )

    private val triagePrimaryModel by lazy {
        buildTriageModel("gemini-4-hydrogen", ThinkingLevel.LOW)
    }

    private val triageFallbackModel by lazy {
        buildTriageModel("gemini-3.5-flash-lite", ThinkingLevel.MINIMAL)
    }

    private val evalSchema = Schema.obj(
        properties = mapOf(
            "answer" to Schema.string(
                description = "Concise answer to the golden evaluation question grounded in the provided policies"
            ),
            "score" to Schema.integer(
                description = "Accuracy & grounding score from 0 to 100 compared against expectedTopic"
            ),
            "passed" to Schema.boolean(
                description = "True if score >= 75 and the answer accurately covers expectedTopic without hallucination"
            ),
            "rationale" to Schema.string(
                description = "Brief 1-sentence grading explanation"
            )
        )
    )

    private fun buildEvalModel(modelName: String, level: ThinkingLevel): GenerativeModel =
        Firebase.ai.generativeModel(
            modelName = modelName,
            generationConfig = generationConfig {
                responseMimeType = "application/json"
                responseSchema = evalSchema
                maxOutputTokens = 4096
                thinkingConfig = thinkingConfig {
                    thinkingLevel = level
                }
            },
            systemInstruction = content {
                text(
                    "You are PolicyDesk Evaluation Grader. First answer the benchmark question strictly using the provided Policy Documents, " +
                        "then objectively score (0-100) how well the policy library supports answering the expectedTopic."
                )
            }
        )

    private val evalPrimaryModel by lazy {
        buildEvalModel("gemini-4-hydrogen", ThinkingLevel.LOW)
    }

    private val evalFallbackModel by lazy {
        buildEvalModel("gemini-3.5-flash-lite", ThinkingLevel.MINIMAL)
    }

    private fun isTransientAiFailure(e: Exception): Boolean {
        if (e is RequestTimeoutException || e is QuotaExceededException) {
            return true
        }
        if (e is ServerException) {
            val message = e.message.orEmpty().lowercase()
            if ("app check" in message || NON_TRANSIENT_HTTP_STATUS_REGEX.containsMatchIn(message)) {
                return false
            }
            return TRANSIENT_HTTP_STATUS_REGEX.containsMatchIn(message) ||
                TRANSIENT_SERVER_ERROR_PHRASES.any { phrase -> phrase in message }
        }
        return false
    }

    private suspend fun <T> runWithFallback(
        primary: GenerativeModel,
        fallback: GenerativeModel,
        block: suspend (GenerativeModel) -> T
    ): T {
        try {
            return withTimeout(PRIMARY_TIMEOUT_MS) { block(primary) }
        } catch (e: TimeoutCancellationException) {
            currentCoroutineContext().ensureActive()
            Log.w(TAG, "Primary model timed out after ${PRIMARY_TIMEOUT_MS}ms; falling back", e)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (!isTransientAiFailure(e)) {
                throw e
            }
            Log.w(TAG, "Primary model hit transient error; falling back", e)
        }
        return withTimeout(FALLBACK_TIMEOUT_MS) { block(fallback) }
    }

    private fun formatPoliciesContext(policies: List<PolicyDoc>): String {
        if (policies.isEmpty()) {
            return "NO POLICY DOCUMENTS AVAILABLE IN WORKSPACE."
        }
        return policies.joinToString(separator = "\n\n---\n\n") { policy ->
            "TITLE: ${policy.title}\nCATEGORY: ${policy.category}\nVERSION: ${policy.version}\nCONTENT:\n${policy.content}"
        }
    }

    suspend fun askPolicyQuestionStream(
        question: String,
        policies: List<PolicyDoc>,
        onStreamingText: (String) -> Unit
    ): PolicyAnswerResult {
        val prompt = buildString {
            appendLine("### Active Policy Documents")
            appendLine(formatPoliciesContext(policies))
            appendLine()
            appendLine("### User Question")
            appendLine(question.trim())
        }

        val fullAnswer = runWithFallback(qaPrimaryModel, qaFallbackModel) { model ->
            onStreamingText("")
            val buffer = StringBuilder()
            model.generateContentStream(prompt).collect { chunk ->
                val delta = chunk.text
                if (!delta.isNullOrEmpty()) {
                    buffer.append(delta)
                    onStreamingText(buffer.toString())
                }
            }
            buffer.toString().trim()
        }

        if (fullAnswer.isBlank()) {
            throw IllegalStateException("Model returned an empty answer.")
        }

        val citedTitles = policies
            .filter { fullAnswer.contains(it.title, ignoreCase = true) }
            .map { it.title }
            .distinct()
            .take(10)

        return PolicyAnswerResult(
            answer = fullAnswer,
            citedPolicyTitles = citedTitles
        )
    }

    suspend fun triageTicket(
        ticket: SupportTicket,
        policies: List<PolicyDoc>
    ): TriageResult {
        val prompt = buildString {
            appendLine("### Active Policy Documents")
            appendLine(formatPoliciesContext(policies))
            appendLine()
            appendLine("### Support Ticket")
            appendLine("Subject: ${ticket.subject}")
            appendLine("Requester: ${ticket.requester}")
            appendLine("Current Category: ${ticket.category}")
            appendLine("Description: ${ticket.description}")
        }

        val jsonString = runWithFallback(triagePrimaryModel, triageFallbackModel) { model ->
            val buffer = StringBuilder()
            model.generateContentStream(prompt).collect { chunk ->
                buffer.append(chunk.text.orEmpty())
            }
            buffer.toString()
        }

        if (jsonString.isBlank()) {
            throw IllegalStateException("Triage model returned empty JSON.")
        }

        val json = JSONObject(jsonString)
        val requiresApproval = json.optBoolean("requiresApproval", false)
        return TriageResult(
            category = TicketCategory.fromRaw(json.optString("category")),
            priority = TicketPriority.fromRaw(json.optString("priority")),
            summary = json.optString("summary").ifBlank { "Triaged by PolicyDesk AI." },
            suggestedReply = json.optString("suggestedReply").ifBlank { "Thank you for reaching out. Our team is reviewing your request." },
            requiresApproval = requiresApproval,
            proposedActionTitle = json.optString("proposedActionTitle").takeIf { requiresApproval && it.isNotBlank() },
            riskLevel = RiskLevel.fromRaw(json.optString("riskLevel"))
        )
    }

    suspend fun evaluateGoldenQuestion(
        evalItem: GoldenEval,
        policies: List<PolicyDoc>
    ): EvalResult {
        val prompt = buildString {
            appendLine("### Active Policy Documents")
            appendLine(formatPoliciesContext(policies))
            appendLine()
            appendLine("### Golden Evaluation Question")
            appendLine(evalItem.question)
            appendLine("### Expected Policy Rule / Topic")
            appendLine(evalItem.expectedTopic)
        }

        val jsonString = runWithFallback(evalPrimaryModel, evalFallbackModel) { model ->
            val buffer = StringBuilder()
            model.generateContentStream(prompt).collect { chunk ->
                buffer.append(chunk.text.orEmpty())
            }
            buffer.toString()
        }

        if (jsonString.isBlank()) {
            throw IllegalStateException("Evaluation model returned empty JSON.")
        }

        val json = JSONObject(jsonString)
        val score = json.optInt("score", 0).coerceIn(0, 100)
        return EvalResult(
            answer = json.optString("answer").ifBlank { "No answer generated." },
            score = score,
            passed = json.optBoolean("passed", score >= 75),
            rationale = json.optString("rationale").ifBlank { "Evaluated against workspace policy documents." }
        )
    }
}
