package com.example.data

import android.content.Context
import com.example.R
import com.example.firebase.OperationType
import com.example.firebase.handleFirestoreError
import com.google.firebase.Firebase
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.auth
import com.google.firebase.firestore.DocumentSnapshot
import com.google.firebase.firestore.FieldValue
import com.google.firebase.firestore.FirebaseFirestore
import com.google.firebase.firestore.FirebaseFirestoreException
import com.google.firebase.firestore.Query
import com.google.firebase.firestore.snapshots
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.emitAll
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.tasks.await

class PolicyRepository(
    private val db: FirebaseFirestore,
    private val auth: FirebaseAuth = Firebase.auth
) {
    constructor(context: Context) : this(
        FirebaseFirestore.getInstance(
            context.applicationContext.getString(R.string.firestore_database_id)
        )
    )

    private fun requireUserId(): String {
        return auth.currentUser?.uid?.takeIf { it.isNotBlank() }
            ?: throw IllegalStateException("User must be signed in with Google before accessing Firestore.")
    }

    private fun userRoot(uid: String) = db.collection("users").document(uid)

    private fun <T> observeUserCollection(
        collectionName: String,
        clazz: Class<T>,
        orderByField: String = "createdAt"
    ): Flow<List<T>> = flow {
        val uid = requireUserId()
        val path = "users/$uid/$collectionName"
        emitAll(
            userRoot(uid).collection(collectionName)
                .orderBy(orderByField, Query.Direction.DESCENDING)
                .snapshots()
                .map { snapshot ->
                    snapshot.toObjects(clazz, DocumentSnapshot.ServerTimestampBehavior.ESTIMATE)
                }
                .catch { error ->
                    val firestoreError = generateSequence(error) { it.cause }
                        .filterIsInstance<FirebaseFirestoreException>()
                        .firstOrNull()
                    if (firestoreError == null && error is CancellationException) throw error
                    val exceptionToLog = firestoreError ?: (error as? Exception)
                    if (exceptionToLog != null && auth.currentUser?.uid == uid) {
                        handleFirestoreError(exceptionToLog, OperationType.LIST, path)
                    }
                    throw error
                }
        )
    }

    fun observePolicies(): Flow<List<PolicyDoc>> =
        observeUserCollection("policies", PolicyDoc::class.java, "updatedAt")

    fun observeTickets(): Flow<List<SupportTicket>> =
        observeUserCollection("tickets", SupportTicket::class.java, "updatedAt")

    fun observePendingActions(): Flow<List<PendingAction>> =
        observeUserCollection("pending_actions", PendingAction::class.java, "createdAt")

    fun observeInteractions(): Flow<List<PolicyInteraction>> =
        observeUserCollection("interactions", PolicyInteraction::class.java, "createdAt")

    fun observeAuditLogs(): Flow<List<AuditLogEntry>> =
        observeUserCollection("audit_logs", AuditLogEntry::class.java, "createdAt")

    fun observeEvals(): Flow<List<GoldenEval>> =
        observeUserCollection("evals", GoldenEval::class.java, "createdAt")

    suspend fun savePolicy(
        policyId: String?,
        title: String,
        category: PolicyCategory,
        version: String,
        content: String,
        actorEmail: String
    ): Result<Unit> {
        val trimmedTitle = title.trim()
        val trimmedVersion = version.trim().ifBlank { "v1.0" }
        val trimmedContent = content.trim()
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/policies"
        return try {
            require(trimmedTitle.length in 3..120) { "Policy title must be 3 to 120 characters." }
            require(trimmedVersion.length in 1..24) { "Version must be 1 to 24 characters." }
            require(trimmedContent.length in 10..8000) { "Policy content must be 10 to 8000 characters." }

            val uid = requireUserId()
            val policiesRef = userRoot(uid).collection("policies")
            if (policyId.isNullOrBlank()) {
                val docRef = policiesRef.document()
                docPath = docRef.path
                val payload = mapOf(
                    "userId" to uid,
                    "title" to trimmedTitle,
                    "category" to category.name,
                    "version" to trimmedVersion,
                    "content" to trimmedContent,
                    "createdAt" to FieldValue.serverTimestamp(),
                    "updatedAt" to FieldValue.serverTimestamp()
                )
                docRef.set(payload).await()
                appendAuditLog(
                    uid = uid,
                    actorEmail = actorEmail,
                    eventType = AuditEventType.POLICY_CREATED,
                    targetTitle = trimmedTitle,
                    details = "Published ${category.label} policy ($trimmedVersion)."
                )
            } else {
                val docRef = policiesRef.document(policyId)
                docPath = docRef.path
                docRef.update(
                    mapOf(
                        "title" to trimmedTitle,
                        "category" to category.name,
                        "version" to trimmedVersion,
                        "content" to trimmedContent,
                        "updatedAt" to FieldValue.serverTimestamp()
                    )
                ).await()
                appendAuditLog(
                    uid = uid,
                    actorEmail = actorEmail,
                    eventType = AuditEventType.POLICY_UPDATED,
                    targetTitle = trimmedTitle,
                    details = "Updated ${category.label} policy to $trimmedVersion."
                )
            }
            Result.success(Unit)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(
                e,
                if (policyId.isNullOrBlank()) OperationType.CREATE else OperationType.UPDATE,
                docPath
            )
            Result.failure(e)
        }
    }

    suspend fun deletePolicy(policy: PolicyDoc, actorEmail: String): Result<Unit> {
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/policies/${policy.id}"
        return try {
            val uid = requireUserId()
            require(policy.id.isNotBlank()) { "Policy ID cannot be blank." }
            val docRef = userRoot(uid).collection("policies").document(policy.id)
            docPath = docRef.path
            docRef.delete().await()
            appendAuditLog(
                uid = uid,
                actorEmail = actorEmail,
                eventType = AuditEventType.POLICY_DELETED,
                targetTitle = policy.title.take(160),
                details = "Removed policy document (${policy.version})."
            )
            Result.success(Unit)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(e, OperationType.DELETE, docPath)
            Result.failure(e)
        }
    }

    suspend fun createTicket(
        subject: String,
        requester: String,
        description: String,
        category: TicketCategory,
        actorEmail: String
    ): Result<String> {
        val trimmedSubject = subject.trim()
        val trimmedRequester = requester.trim()
        val trimmedDescription = description.trim()
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/tickets"
        return try {
            require(trimmedSubject.length in 3..140) { "Subject must be 3 to 140 characters." }
            require(trimmedRequester.length in 2..100) { "Requester must be 2 to 100 characters." }
            require(trimmedDescription.length in 5..4000) { "Description must be 5 to 4000 characters." }

            val uid = requireUserId()
            val docRef = userRoot(uid).collection("tickets").document()
            docPath = docRef.path
            val payload = mapOf(
                "userId" to uid,
                "subject" to trimmedSubject,
                "requester" to trimmedRequester,
                "description" to trimmedDescription,
                "category" to category.name,
                "priority" to TicketPriority.MEDIUM.name,
                "status" to TicketStatus.OPEN.name,
                "requiresApproval" to false,
                "createdAt" to FieldValue.serverTimestamp(),
                "updatedAt" to FieldValue.serverTimestamp()
            )
            docRef.set(payload).await()
            appendAuditLog(
                uid = uid,
                actorEmail = actorEmail,
                eventType = AuditEventType.TICKET_CREATED,
                targetTitle = trimmedSubject,
                details = "Ticket filed by $trimmedRequester under ${category.label}."
            )
            Result.success(docRef.id)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(e, OperationType.CREATE, docPath)
            Result.failure(e)
        }
    }

    suspend fun applyTicketTriage(
        ticket: SupportTicket,
        triage: TriageResult,
        actorEmail: String
    ): Result<Unit> {
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/tickets/${ticket.id}"
        return try {
            val uid = requireUserId()
            require(ticket.id.isNotBlank()) { "Ticket ID cannot be blank." }
            require(ticket.status != TicketStatus.RESOLVED.name) { "Resolved tickets cannot be re-triaged." }

            val newStatus = if (triage.requiresApproval) {
                TicketStatus.AWAITING_APPROVAL
            } else {
                TicketStatus.TRIAGED
            }
            val safeSummary = triage.summary.trim().take(1500)
            val safeReply = triage.suggestedReply.trim().take(3000)

            val ticketRef = userRoot(uid).collection("tickets").document(ticket.id)
            docPath = ticketRef.path
            val updateMap = mapOf(
                "category" to triage.category.name,
                "priority" to triage.priority.name,
                "status" to newStatus.name,
                "aiSummary" to safeSummary.ifBlank { null },
                "suggestedReply" to safeReply.ifBlank { null },
                "requiresApproval" to triage.requiresApproval,
                "updatedAt" to FieldValue.serverTimestamp()
            ).filterValues { it != null }
            ticketRef.update(updateMap).await()

            if (triage.requiresApproval) {
                val actionRef = userRoot(uid).collection("pending_actions").document()
                val actionTitle = (triage.proposedActionTitle?.trim()?.takeIf { it.length >= 3 }
                    ?: "Approve exception for ${ticket.subject}").take(160)
                val rationale = safeSummary.ifBlank { "Escalated by AI triage policy rules." }.take(1000)
                val actionPayload = mapOf(
                    "userId" to uid,
                    "ticketId" to ticket.id,
                    "ticketSubject" to ticket.subject.take(140),
                    "actionTitle" to actionTitle,
                    "rationale" to rationale,
                    "riskLevel" to triage.riskLevel.name,
                    "status" to ActionStatus.PENDING.name,
                    "createdAt" to FieldValue.serverTimestamp(),
                    "updatedAt" to FieldValue.serverTimestamp()
                )
                actionRef.set(actionPayload).await()
            }

            appendAuditLog(
                uid = uid,
                actorEmail = actorEmail,
                eventType = AuditEventType.TICKET_TRIAGED,
                targetTitle = ticket.subject.take(160),
                details = "AI triaged as ${triage.priority.label} (${triage.category.label})" +
                    if (triage.requiresApproval) "; escalated for human approval." else "."
            )
            Result.success(Unit)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(e, OperationType.UPDATE, docPath)
            Result.failure(e)
        }
    }

    suspend fun resolveTicket(ticket: SupportTicket, actorEmail: String): Result<Unit> {
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/tickets/${ticket.id}"
        return try {
            val uid = requireUserId()
            require(ticket.id.isNotBlank()) { "Ticket ID cannot be blank." }
            require(ticket.status != TicketStatus.RESOLVED.name) { "Ticket is already resolved." }
            val docRef = userRoot(uid).collection("tickets").document(ticket.id)
            docPath = docRef.path
            docRef.update(
                mapOf(
                    "status" to TicketStatus.RESOLVED.name,
                    "updatedAt" to FieldValue.serverTimestamp()
                )
            ).await()
            appendAuditLog(
                uid = uid,
                actorEmail = actorEmail,
                eventType = AuditEventType.TICKET_RESOLVED,
                targetTitle = ticket.subject.take(160),
                details = "Marked ticket resolved."
            )
            Result.success(Unit)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(e, OperationType.UPDATE, docPath)
            Result.failure(e)
        }
    }

    suspend fun deleteTicket(ticket: SupportTicket): Result<Unit> {
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/tickets/${ticket.id}"
        return try {
            val uid = requireUserId()
            require(ticket.id.isNotBlank()) { "Ticket ID cannot be blank." }
            val docRef = userRoot(uid).collection("tickets").document(ticket.id)
            docPath = docRef.path
            docRef.delete().await()
            Result.success(Unit)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(e, OperationType.DELETE, docPath)
            Result.failure(e)
        }
    }

    suspend fun decidePendingAction(
        action: PendingAction,
        approved: Boolean,
        reviewerNote: String,
        actorEmail: String
    ): Result<Unit> {
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/pending_actions/${action.id}"
        return try {
            val uid = requireUserId()
            require(action.id.isNotBlank()) { "Action ID cannot be blank." }
            require(action.status == ActionStatus.PENDING.name) { "This action has already been decided." }
            val targetStatus = if (approved) ActionStatus.APPROVED else ActionStatus.REJECTED
            val trimmedNote = reviewerNote.trim().take(500)

            val docRef = userRoot(uid).collection("pending_actions").document(action.id)
            docPath = docRef.path
            val updatePayload = mapOf(
                "status" to targetStatus.name,
                "reviewerNote" to trimmedNote.ifBlank { null },
                "updatedAt" to FieldValue.serverTimestamp()
            ).filterValues { it != null }
            docRef.update(updatePayload).await()

            appendAuditLog(
                uid = uid,
                actorEmail = actorEmail,
                eventType = if (approved) AuditEventType.ACTION_APPROVED else AuditEventType.ACTION_REJECTED,
                targetTitle = action.actionTitle.take(160),
                details = "${targetStatus.label} for ticket '${action.ticketSubject}'" +
                    if (trimmedNote.isNotBlank()) " — Note: $trimmedNote" else "."
            )
            Result.success(Unit)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(e, OperationType.UPDATE, docPath)
            Result.failure(e)
        }
    }

    suspend fun recordInteraction(
        question: String,
        answer: String,
        citedPolicyTitles: List<String>,
        actorEmail: String
    ): Result<String> {
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/interactions"
        return try {
            val uid = requireUserId()
            val safeQuestion = question.trim().take(1000)
            val safeAnswer = answer.trim().take(8000)
            require(safeQuestion.length >= 2) { "Question is too short." }
            require(safeAnswer.isNotEmpty()) { "Answer cannot be empty." }

            val docRef = userRoot(uid).collection("interactions").document()
            docPath = docRef.path
            val payload = mapOf(
                "userId" to uid,
                "question" to safeQuestion,
                "answer" to safeAnswer,
                "citedPolicyTitles" to citedPolicyTitles.take(10),
                "feedbackRating" to FeedbackRating.NONE.name,
                "createdAt" to FieldValue.serverTimestamp(),
                "updatedAt" to FieldValue.serverTimestamp()
            )
            docRef.set(payload).await()
            appendAuditLog(
                uid = uid,
                actorEmail = actorEmail,
                eventType = AuditEventType.QA_ASKED,
                targetTitle = safeQuestion.take(160),
                details = if (citedPolicyTitles.isEmpty()) {
                    "Answered policy Q&A without matching local policies."
                } else {
                    "Cited ${citedPolicyTitles.joinToString(", ")}."
                }
            )
            Result.success(docRef.id)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(e, OperationType.CREATE, docPath)
            Result.failure(e)
        }
    }

    suspend fun rateInteraction(
        interactionId: String,
        rating: FeedbackRating
    ): Result<Unit> {
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/interactions/$interactionId"
        return try {
            val uid = requireUserId()
            require(interactionId.isNotBlank()) { "Interaction ID cannot be blank." }
            val docRef = userRoot(uid).collection("interactions").document(interactionId)
            docPath = docRef.path
            docRef.update(
                mapOf(
                    "feedbackRating" to rating.name,
                    "updatedAt" to FieldValue.serverTimestamp()
                )
            ).await()
            Result.success(Unit)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(e, OperationType.UPDATE, docPath)
            Result.failure(e)
        }
    }

    suspend fun createGoldenEval(
        question: String,
        expectedTopic: String
    ): Result<Unit> {
        val trimmedQ = question.trim()
        val trimmedTopic = expectedTopic.trim()
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/evals"
        return try {
            require(trimmedQ.length in 5..500) { "Question must be 5 to 500 characters." }
            require(trimmedTopic.length in 2..200) { "Expected topic must be 2 to 200 characters." }

            val uid = requireUserId()
            val docRef = userRoot(uid).collection("evals").document()
            docPath = docRef.path
            val payload = mapOf(
                "userId" to uid,
                "question" to trimmedQ,
                "expectedTopic" to trimmedTopic,
                "lastScore" to 0L,
                "evalStatus" to EvalStatus.NOT_RUN.name,
                "createdAt" to FieldValue.serverTimestamp(),
                "updatedAt" to FieldValue.serverTimestamp()
            )
            docRef.set(payload).await()
            Result.success(Unit)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(e, OperationType.CREATE, docPath)
            Result.failure(e)
        }
    }

    suspend fun saveEvalResult(
        evalItem: GoldenEval,
        result: EvalResult,
        actorEmail: String
    ): Result<Unit> {
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/evals/${evalItem.id}"
        return try {
            val uid = requireUserId()
            require(evalItem.id.isNotBlank()) { "Eval ID cannot be blank." }
            val clampedScore = result.score.coerceIn(0, 100).toLong()
            val status = if (result.passed) EvalStatus.PASSED else EvalStatus.NEEDS_WORK

            val docRef = userRoot(uid).collection("evals").document(evalItem.id)
            docPath = docRef.path
            val updateMap = mapOf(
                "lastAnswer" to result.answer.trim().take(4000).ifBlank { null },
                "lastScore" to clampedScore,
                "evalStatus" to status.name,
                "rationale" to result.rationale.trim().take(1000).ifBlank { null },
                "updatedAt" to FieldValue.serverTimestamp()
            ).filterValues { it != null }
            docRef.update(updateMap).await()

            appendAuditLog(
                uid = uid,
                actorEmail = actorEmail,
                eventType = AuditEventType.EVAL_RUN,
                targetTitle = evalItem.question.take(160),
                details = "Eval scored $clampedScore/100 (${status.label})."
            )
            Result.success(Unit)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(e, OperationType.UPDATE, docPath)
            Result.failure(e)
        }
    }

    suspend fun deleteGoldenEval(evalItem: GoldenEval): Result<Unit> {
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/evals/${evalItem.id}"
        return try {
            val uid = requireUserId()
            require(evalItem.id.isNotBlank()) { "Eval ID cannot be blank." }
            val docRef = userRoot(uid).collection("evals").document(evalItem.id)
            docPath = docRef.path
            docRef.delete().await()
            Result.success(Unit)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(e, OperationType.DELETE, docPath)
            Result.failure(e)
        }
    }

    suspend fun bootstrapStarterWorkspace(actorEmail: String): Result<Unit> {
        var docPath = "users/${auth.currentUser?.uid ?: "unauthenticated"}/policies"
        return try {
            val uid = requireUserId()
            val root = userRoot(uid)

            val starterPolicies = listOf(
                Triple(
                    "Refund & Billing Exceptions Policy",
                    PolicyCategory.SUPPORT,
                    "Standard SaaS subscription refunds are automatically eligible within 30 calendar days of renewal for unused seats. Refunds between 31 and 60 days, or above $500, require Finance Lead human approval and must log a goodwill exception rationale."
                ),
                Triple(
                    "Production Access & PII Protection Policy",
                    PolicyCategory.SECURITY,
                    "Direct read access to production customer PII tables requires a time-boxed ticket (max 4 hours), Security Officer approval, and MFA hardware key verification. Sharing unmasked customer emails or payment identifiers in external chat is strictly prohibited."
                ),
                Triple(
                    "Travel & Meal Expense Policy",
                    PolicyCategory.HR,
                    "Employees traveling on company business may expense up to $75/day for meals with itemized receipts. Airfare must be economy class for flights under 6 hours. Alcohol purchases over $25 require manager sign-off."
                )
            )

            for ((title, cat, body) in starterPolicies) {
                val pRef = root.collection("policies").document()
                docPath = pRef.path
                pRef.set(
                    mapOf(
                        "userId" to uid,
                        "title" to title,
                        "category" to cat.name,
                        "version" to "v1.0",
                        "content" to body,
                        "createdAt" to FieldValue.serverTimestamp(),
                        "updatedAt" to FieldValue.serverTimestamp()
                    )
                ).await()
            }

            val tRef1 = root.collection("tickets").document()
            docPath = tRef1.path
            tRef1.set(
                mapOf(
                    "userId" to uid,
                    "subject" to "Annual renewal refund request (42 days post-charge)",
                    "requester" to "maya.lin@northwind.io",
                    "description" to "Customer renewed annual Pro plan ($1,200) 42 days ago, hasn't used seats due to migration delay, and requests a full refund.",
                    "category" to TicketCategory.BILLING.name,
                    "priority" to TicketPriority.MEDIUM.name,
                    "status" to TicketStatus.OPEN.name,
                    "requiresApproval" to false,
                    "createdAt" to FieldValue.serverTimestamp(),
                    "updatedAt" to FieldValue.serverTimestamp()
                )
            ).await()

            val tRef2 = root.collection("tickets").document()
            docPath = tRef2.path
            tRef2.set(
                mapOf(
                    "userId" to uid,
                    "subject" to "Temporary production PII log query access",
                    "requester" to "devon.ops@internal.io",
                    "description" to "On-call engineer needs 2-hour read access to production customer email audit table to investigate webhook delivery failure.",
                    "category" to TicketCategory.ACCESS.name,
                    "priority" to TicketPriority.HIGH.name,
                    "status" to TicketStatus.OPEN.name,
                    "requiresApproval" to false,
                    "createdAt" to FieldValue.serverTimestamp(),
                    "updatedAt" to FieldValue.serverTimestamp()
                )
            ).await()

            val evals = listOf(
                "When does a subscription refund require Finance Lead approval?" to "Over 30 days (31-60 days) or above $500 requires Finance Lead approval",
                "What is the maximum duration for temporary production PII access?" to "4 hours maximum with Security Officer approval and MFA verification"
            )
            for ((q, expected) in evals) {
                val eRef = root.collection("evals").document()
                docPath = eRef.path
                eRef.set(
                    mapOf(
                        "userId" to uid,
                        "question" to q,
                        "expectedTopic" to expected,
                        "lastScore" to 0L,
                        "evalStatus" to EvalStatus.NOT_RUN.name,
                        "createdAt" to FieldValue.serverTimestamp(),
                        "updatedAt" to FieldValue.serverTimestamp()
                    )
                ).await()
            }

            appendAuditLog(
                uid = uid,
                actorEmail = actorEmail,
                eventType = AuditEventType.POLICY_CREATED,
                targetTitle = "Starter Governance Pack",
                details = "Loaded 3 starter policies, 2 support tickets, and 2 golden eval benchmarks."
            )
            Result.success(Unit)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            handleFirestoreError(e, OperationType.CREATE, docPath)
            Result.failure(e)
        }
    }

    private suspend fun appendAuditLog(
        uid: String,
        actorEmail: String,
        eventType: AuditEventType,
        targetTitle: String,
        details: String
    ) {
        val logRef = userRoot(uid).collection("audit_logs").document()
        val safeEmail = actorEmail.ifBlank { "workspace-user" }.take(120)
        logRef.set(
            mapOf(
                "userId" to uid,
                "actorEmail" to safeEmail,
                "eventType" to eventType.name,
                "targetTitle" to targetTitle.ifBlank { "Item" }.take(160),
                "details" to details.ifBlank { eventType.label }.take(600),
                "createdAt" to FieldValue.serverTimestamp()
            )
        ).await()
    }
}
