package com.example.ui

import android.util.Log
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.ai.PolicyAiService
import com.example.data.AuditLogEntry
import com.example.data.FeedbackRating
import com.example.data.GoldenEval
import com.example.data.PendingAction
import com.example.data.PolicyCategory
import com.example.data.PolicyDoc
import com.example.data.PolicyInteraction
import com.example.data.PolicyRepository
import com.example.data.SupportTicket
import com.example.data.TicketCategory
import com.google.firebase.firestore.FirebaseFirestoreException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

sealed interface UiState<out T> {
    data object Loading : UiState<Nothing>
    data class Success<T>(val data: T) : UiState<T>
    data class Error(val message: String) : UiState<Nothing>
}

data class AiOperationState(
    val isAskingQa: Boolean = false,
    val streamingAnswer: String = "",
    val qaError: String? = null,
    val triagingTicketId: String? = null,
    val runningEvalId: String? = null,
    val isBootstrapping: Boolean = false,
    val isSubmittingMutation: Boolean = false,
    val bannerMessage: String? = null,
    val bannerIsError: Boolean = false
)

class PolicyDeskViewModel(
    private val repository: PolicyRepository,
    private val aiService: PolicyAiService,
    private val currentUserId: String,
    private val currentUserEmail: String
) : ViewModel() {

    private val _aiState = MutableStateFlow(AiOperationState())
    val aiState: StateFlow<AiOperationState> = _aiState.asStateFlow()

    val policiesState: StateFlow<UiState<List<PolicyDoc>>> =
        repository.observePolicies().toUiStateFlow("policies")

    val ticketsState: StateFlow<UiState<List<SupportTicket>>> =
        repository.observeTickets().toUiStateFlow("tickets")

    val pendingActionsState: StateFlow<UiState<List<PendingAction>>> =
        repository.observePendingActions().toUiStateFlow("pending actions")

    val interactionsState: StateFlow<UiState<List<PolicyInteraction>>> =
        repository.observeInteractions().toUiStateFlow("interactions")

    val auditLogsState: StateFlow<UiState<List<AuditLogEntry>>> =
        repository.observeAuditLogs().toUiStateFlow("audit logs")

    val evalsState: StateFlow<UiState<List<GoldenEval>>> =
        repository.observeEvals().toUiStateFlow("evals")

    private fun <T> Flow<List<T>>.toUiStateFlow(label: String): StateFlow<UiState<List<T>>> =
        map<List<T>, UiState<List<T>>> { UiState.Success(it) }
            .catch { error ->
                val firestoreError = generateSequence(error) { it.cause }
                    .filterIsInstance<FirebaseFirestoreException>()
                    .firstOrNull()
                if (firestoreError == null && error is CancellationException) throw error
                val rootError = firestoreError ?: error
                Log.w(TAG, "Error observing $label for $currentUserId", rootError)
                emit(UiState.Error(rootError.message ?: "Failed to load $label"))
            }
            .stateIn(
                scope = viewModelScope,
                started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MILLIS),
                initialValue = UiState.Loading
            )

    fun dismissBanner() {
        _aiState.update { it.copy(bannerMessage = null, qaError = null) }
    }

    fun bootstrapStarterWorkspace() {
        if (_aiState.value.isBootstrapping) return
        viewModelScope.launch {
            _aiState.update { it.copy(isBootstrapping = true, bannerMessage = null) }
            val result = repository.bootstrapStarterWorkspace(currentUserEmail)
            _aiState.update {
                if (result.isSuccess) {
                    it.copy(
                        isBootstrapping = false,
                        bannerMessage = "Starter policies, tickets, and evals loaded.",
                        bannerIsError = false
                    )
                } else {
                    it.copy(
                        isBootstrapping = false,
                        bannerMessage = result.exceptionOrNull()?.localizedMessage
                            ?: "Could not load starter workspace.",
                        bannerIsError = true
                    )
                }
            }
        }
    }

    fun askPolicyQuestion(question: String) {
        val trimmed = question.trim()
        if (trimmed.length < 2) {
            _aiState.update { it.copy(qaError = "Please enter a policy question.") }
            return
        }
        val activePolicies = (policiesState.value as? UiState.Success)?.data.orEmpty()
        viewModelScope.launch {
            _aiState.update {
                it.copy(
                    isAskingQa = true,
                    streamingAnswer = "",
                    qaError = null
                )
            }
            try {
                val answerResult = aiService.askPolicyQuestionStream(
                    question = trimmed,
                    policies = activePolicies,
                    onStreamingText = { partial ->
                        _aiState.update { it.copy(streamingAnswer = partial) }
                    }
                )
                val saveResult = repository.recordInteraction(
                    question = trimmed,
                    answer = answerResult.answer,
                    citedPolicyTitles = answerResult.citedPolicyTitles,
                    actorEmail = currentUserEmail
                )
                _aiState.update {
                    it.copy(
                        isAskingQa = false,
                        streamingAnswer = "",
                        qaError = saveResult.exceptionOrNull()?.localizedMessage
                    )
                }
            } catch (e: TimeoutCancellationException) {
                Log.e(TAG, "Policy Q&A timed out", e)
                _aiState.update {
                    it.copy(
                        isAskingQa = false,
                        streamingAnswer = "",
                        qaError = "Gemini request timed out. Please try again."
                    )
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e(TAG, "Policy Q&A failed", e)
                _aiState.update {
                    it.copy(
                        isAskingQa = false,
                        streamingAnswer = "",
                        qaError = e.localizedMessage ?: "AI query failed."
                    )
                }
            }
        }
    }

    fun rateInteraction(interactionId: String, rating: FeedbackRating) {
        viewModelScope.launch {
            val res = repository.rateInteraction(interactionId, rating)
            if (res.isFailure) {
                _aiState.update {
                    it.copy(
                        bannerMessage = res.exceptionOrNull()?.localizedMessage
                            ?: "Failed to save feedback.",
                        bannerIsError = true
                    )
                }
            }
        }
    }

    fun createTicket(
        subject: String,
        requester: String,
        description: String,
        category: TicketCategory,
        onCreated: () -> Unit = {}
    ) {
        viewModelScope.launch {
            _aiState.update { it.copy(isSubmittingMutation = true) }
            val result = repository.createTicket(
                subject = subject,
                requester = requester,
                description = description,
                category = category,
                actorEmail = currentUserEmail
            )
            _aiState.update {
                if (result.isSuccess) {
                    onCreated()
                    it.copy(
                        isSubmittingMutation = false,
                        bannerMessage = "Support ticket created.",
                        bannerIsError = false
                    )
                } else {
                    it.copy(
                        isSubmittingMutation = false,
                        bannerMessage = result.exceptionOrNull()?.localizedMessage
                            ?: "Could not create ticket.",
                        bannerIsError = true
                    )
                }
            }
        }
    }

    fun triageTicketWithAi(ticket: SupportTicket) {
        if (_aiState.value.triagingTicketId != null) return
        val activePolicies = (policiesState.value as? UiState.Success)?.data.orEmpty()
        viewModelScope.launch {
            _aiState.update { it.copy(triagingTicketId = ticket.id, bannerMessage = null) }
            try {
                val triage = aiService.triageTicket(ticket, activePolicies)
                val saveRes = repository.applyTicketTriage(ticket, triage, currentUserEmail)
                _aiState.update {
                    if (saveRes.isSuccess) {
                        it.copy(
                            triagingTicketId = null,
                            bannerMessage = if (triage.requiresApproval) {
                                "Triaged & escalated for human approval."
                            } else {
                                "Ticket triaged with policy-grounded reply."
                            },
                            bannerIsError = false
                        )
                    } else {
                        it.copy(
                            triagingTicketId = null,
                            bannerMessage = saveRes.exceptionOrNull()?.localizedMessage
                                ?: "Failed to save triage results.",
                            bannerIsError = true
                        )
                    }
                }
            } catch (e: TimeoutCancellationException) {
                Log.e(TAG, "Ticket triage timed out", e)
                _aiState.update {
                    it.copy(
                        triagingTicketId = null,
                        bannerMessage = "AI triage timed out. Please retry.",
                        bannerIsError = true
                    )
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e(TAG, "Ticket triage failed", e)
                _aiState.update {
                    it.copy(
                        triagingTicketId = null,
                        bannerMessage = e.localizedMessage ?: "AI triage failed.",
                        bannerIsError = true
                    )
                }
            }
        }
    }

    fun resolveTicket(ticket: SupportTicket) {
        viewModelScope.launch {
            val res = repository.resolveTicket(ticket, currentUserEmail)
            _aiState.update {
                if (res.isSuccess) {
                    it.copy(bannerMessage = "Ticket marked resolved.", bannerIsError = false)
                } else {
                    it.copy(
                        bannerMessage = res.exceptionOrNull()?.localizedMessage ?: "Failed to resolve ticket.",
                        bannerIsError = true
                    )
                }
            }
        }
    }

    fun deleteTicket(ticket: SupportTicket) {
        viewModelScope.launch {
            val res = repository.deleteTicket(ticket)
            if (res.isFailure) {
                _aiState.update {
                    it.copy(
                        bannerMessage = res.exceptionOrNull()?.localizedMessage ?: "Failed to delete ticket.",
                        bannerIsError = true
                    )
                }
            }
        }
    }

    fun decidePendingAction(action: PendingAction, approved: Boolean, reviewerNote: String) {
        viewModelScope.launch {
            _aiState.update { it.copy(isSubmittingMutation = true) }
            val res = repository.decidePendingAction(
                action = action,
                approved = approved,
                reviewerNote = reviewerNote,
                actorEmail = currentUserEmail
            )
            _aiState.update {
                if (res.isSuccess) {
                    it.copy(
                        isSubmittingMutation = false,
                        bannerMessage = if (approved) "Action approved & logged." else "Action rejected & logged.",
                        bannerIsError = false
                    )
                } else {
                    it.copy(
                        isSubmittingMutation = false,
                        bannerMessage = res.exceptionOrNull()?.localizedMessage ?: "Decision failed.",
                        bannerIsError = true
                    )
                }
            }
        }
    }

    fun savePolicy(
        policyId: String?,
        title: String,
        category: PolicyCategory,
        version: String,
        content: String,
        onSaved: () -> Unit = {}
    ) {
        viewModelScope.launch {
            _aiState.update { it.copy(isSubmittingMutation = true) }
            val res = repository.savePolicy(
                policyId = policyId,
                title = title,
                category = category,
                version = version,
                content = content,
                actorEmail = currentUserEmail
            )
            _aiState.update {
                if (res.isSuccess) {
                    onSaved()
                    it.copy(
                        isSubmittingMutation = false,
                        bannerMessage = if (policyId == null) "Policy published." else "Policy updated.",
                        bannerIsError = false
                    )
                } else {
                    it.copy(
                        isSubmittingMutation = false,
                        bannerMessage = res.exceptionOrNull()?.localizedMessage ?: "Failed to save policy.",
                        bannerIsError = true
                    )
                }
            }
        }
    }

    fun deletePolicy(policy: PolicyDoc) {
        viewModelScope.launch {
            val res = repository.deletePolicy(policy, currentUserEmail)
            _aiState.update {
                if (res.isSuccess) {
                    it.copy(bannerMessage = "Policy deleted.", bannerIsError = false)
                } else {
                    it.copy(
                        bannerMessage = res.exceptionOrNull()?.localizedMessage ?: "Failed to delete policy.",
                        bannerIsError = true
                    )
                }
            }
        }
    }

    fun createGoldenEval(question: String, expectedTopic: String, onCreated: () -> Unit = {}) {
        viewModelScope.launch {
            _aiState.update { it.copy(isSubmittingMutation = true) }
            val res = repository.createGoldenEval(question, expectedTopic)
            _aiState.update {
                if (res.isSuccess) {
                    onCreated()
                    it.copy(
                        isSubmittingMutation = false,
                        bannerMessage = "Golden eval added.",
                        bannerIsError = false
                    )
                } else {
                    it.copy(
                        isSubmittingMutation = false,
                        bannerMessage = res.exceptionOrNull()?.localizedMessage ?: "Failed to add eval.",
                        bannerIsError = true
                    )
                }
            }
        }
    }

    fun runGoldenEval(evalItem: GoldenEval) {
        if (_aiState.value.runningEvalId != null) return
        val activePolicies = (policiesState.value as? UiState.Success)?.data.orEmpty()
        viewModelScope.launch {
            _aiState.update { it.copy(runningEvalId = evalItem.id, bannerMessage = null) }
            try {
                val result = aiService.evaluateGoldenQuestion(evalItem, activePolicies)
                val saveRes = repository.saveEvalResult(evalItem, result, currentUserEmail)
                _aiState.update {
                    if (saveRes.isSuccess) {
                        it.copy(
                            runningEvalId = null,
                            bannerMessage = "Eval scored ${result.score}/100.",
                            bannerIsError = false
                        )
                    } else {
                        it.copy(
                            runningEvalId = null,
                            bannerMessage = saveRes.exceptionOrNull()?.localizedMessage ?: "Failed to save eval.",
                            bannerIsError = true
                        )
                    }
                }
            } catch (e: TimeoutCancellationException) {
                Log.e(TAG, "Eval timed out", e)
                _aiState.update {
                    it.copy(
                        runningEvalId = null,
                        bannerMessage = "Evaluation timed out. Please retry.",
                        bannerIsError = true
                    )
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e(TAG, "Eval failed", e)
                _aiState.update {
                    it.copy(
                        runningEvalId = null,
                        bannerMessage = e.localizedMessage ?: "Evaluation failed.",
                        bannerIsError = true
                    )
                }
            }
        }
    }

    fun deleteGoldenEval(evalItem: GoldenEval) {
        viewModelScope.launch {
            repository.deleteGoldenEval(evalItem)
        }
    }

    private companion object {
        const val TAG = "PolicyDeskVM"
        const val STOP_TIMEOUT_MILLIS = 5000L
    }
}
