package com.example.data

import androidx.annotation.Keep
import com.google.firebase.Timestamp
import com.google.firebase.firestore.DocumentId
import com.google.firebase.firestore.IgnoreExtraProperties
import com.google.firebase.firestore.ServerTimestamp

enum class PolicyCategory(val label: String) {
    SECURITY("Security"),
    HR("HR & People"),
    COMPLIANCE("Compliance"),
    SUPPORT("Support SLA"),
    GENERAL("General");

    companion object {
        fun fromRaw(raw: String?): PolicyCategory =
            entries.firstOrNull { it.name.equals(raw, ignoreCase = true) } ?: GENERAL
    }
}

enum class TicketCategory(val label: String) {
    BILLING("Billing"),
    ACCESS("Access"),
    COMPLIANCE("Compliance"),
    GENERAL("General");

    companion object {
        fun fromRaw(raw: String?): TicketCategory =
            entries.firstOrNull { it.name.equals(raw, ignoreCase = true) } ?: GENERAL
    }
}

enum class TicketPriority(val label: String) {
    LOW("Low"),
    MEDIUM("Medium"),
    HIGH("High"),
    URGENT("Urgent");

    companion object {
        fun fromRaw(raw: String?): TicketPriority =
            entries.firstOrNull { it.name.equals(raw, ignoreCase = true) } ?: MEDIUM
    }
}

enum class TicketStatus(val label: String) {
    OPEN("Open"),
    TRIAGED("Triaged"),
    AWAITING_APPROVAL("Awaiting Approval"),
    RESOLVED("Resolved");

    companion object {
        fun fromRaw(raw: String?): TicketStatus =
            entries.firstOrNull { it.name.equals(raw, ignoreCase = true) } ?: OPEN
    }
}

enum class RiskLevel(val label: String) {
    MEDIUM("Medium"),
    HIGH("High"),
    CRITICAL("Critical");

    companion object {
        fun fromRaw(raw: String?): RiskLevel =
            entries.firstOrNull { it.name.equals(raw, ignoreCase = true) } ?: HIGH
    }
}

enum class ActionStatus(val label: String) {
    PENDING("Pending"),
    APPROVED("Approved"),
    REJECTED("Rejected");

    companion object {
        fun fromRaw(raw: String?): ActionStatus =
            entries.firstOrNull { it.name.equals(raw, ignoreCase = true) } ?: PENDING
    }
}

enum class FeedbackRating(val label: String) {
    NONE("Unrated"),
    HELPFUL("Helpful"),
    NEEDS_REVIEW("Needs Review");

    companion object {
        fun fromRaw(raw: String?): FeedbackRating =
            entries.firstOrNull { it.name.equals(raw, ignoreCase = true) } ?: NONE
    }
}

enum class AuditEventType(val label: String) {
    POLICY_CREATED("Policy Created"),
    POLICY_UPDATED("Policy Updated"),
    POLICY_DELETED("Policy Deleted"),
    TICKET_CREATED("Ticket Created"),
    TICKET_TRIAGED("Ticket Triaged"),
    TICKET_RESOLVED("Ticket Resolved"),
    ACTION_APPROVED("Action Approved"),
    ACTION_REJECTED("Action Rejected"),
    EVAL_RUN("Eval Executed"),
    QA_ASKED("Policy Q&A");

    companion object {
        fun fromRaw(raw: String?): AuditEventType =
            entries.firstOrNull { it.name.equals(raw, ignoreCase = true) } ?: QA_ASKED
    }
}

enum class EvalStatus(val label: String) {
    NOT_RUN("Not Run"),
    PASSED("Passed"),
    NEEDS_WORK("Needs Work");

    companion object {
        fun fromRaw(raw: String?): EvalStatus =
            entries.firstOrNull { it.name.equals(raw, ignoreCase = true) } ?: NOT_RUN
    }
}

@Keep
@IgnoreExtraProperties
data class PolicyDoc(
    @DocumentId val id: String = "",
    val userId: String = "",
    val title: String = "",
    val category: String = PolicyCategory.GENERAL.name,
    val version: String = "v1.0",
    val content: String = "",
    @ServerTimestamp val createdAt: Timestamp? = null,
    @ServerTimestamp val updatedAt: Timestamp? = null
)

@Keep
@IgnoreExtraProperties
data class SupportTicket(
    @DocumentId val id: String = "",
    val userId: String = "",
    val subject: String = "",
    val requester: String = "",
    val description: String = "",
    val category: String = TicketCategory.GENERAL.name,
    val priority: String = TicketPriority.MEDIUM.name,
    val status: String = TicketStatus.OPEN.name,
    val aiSummary: String? = null,
    val suggestedReply: String? = null,
    val requiresApproval: Boolean = false,
    @ServerTimestamp val createdAt: Timestamp? = null,
    @ServerTimestamp val updatedAt: Timestamp? = null
)

@Keep
@IgnoreExtraProperties
data class PendingAction(
    @DocumentId val id: String = "",
    val userId: String = "",
    val ticketId: String = "",
    val ticketSubject: String = "",
    val actionTitle: String = "",
    val rationale: String = "",
    val riskLevel: String = RiskLevel.HIGH.name,
    val status: String = ActionStatus.PENDING.name,
    val reviewerNote: String? = null,
    @ServerTimestamp val createdAt: Timestamp? = null,
    @ServerTimestamp val updatedAt: Timestamp? = null
)

@Keep
@IgnoreExtraProperties
data class PolicyInteraction(
    @DocumentId val id: String = "",
    val userId: String = "",
    val question: String = "",
    val answer: String = "",
    val citedPolicyTitles: List<String> = emptyList(),
    val feedbackRating: String = FeedbackRating.NONE.name,
    @ServerTimestamp val createdAt: Timestamp? = null,
    @ServerTimestamp val updatedAt: Timestamp? = null
)

@Keep
@IgnoreExtraProperties
data class AuditLogEntry(
    @DocumentId val id: String = "",
    val userId: String = "",
    val actorEmail: String = "",
    val eventType: String = AuditEventType.QA_ASKED.name,
    val targetTitle: String = "",
    val details: String = "",
    @ServerTimestamp val createdAt: Timestamp? = null
)

@Keep
@IgnoreExtraProperties
data class GoldenEval(
    @DocumentId val id: String = "",
    val userId: String = "",
    val question: String = "",
    val expectedTopic: String = "",
    val lastAnswer: String? = null,
    val lastScore: Long = 0L,
    val evalStatus: String = EvalStatus.NOT_RUN.name,
    val rationale: String? = null,
    @ServerTimestamp val createdAt: Timestamp? = null,
    @ServerTimestamp val updatedAt: Timestamp? = null
)

data class TriageResult(
    val category: TicketCategory,
    val priority: TicketPriority,
    val summary: String,
    val suggestedReply: String,
    val requiresApproval: Boolean,
    val proposedActionTitle: String?,
    val riskLevel: RiskLevel
)

data class EvalResult(
    val answer: String,
    val score: Int,
    val passed: Boolean,
    val rationale: String
)

data class PolicyAnswerResult(
    val answer: String,
    val citedPolicyTitles: List<String>
)
