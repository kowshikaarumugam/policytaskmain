package com.example.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.ConfirmationNumber
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import com.example.data.SupportTicket
import com.example.data.TicketCategory
import com.example.data.TicketPriority
import com.example.data.TicketStatus
import com.example.ui.AiOperationState
import com.example.ui.UiState
import com.example.ui.components.EmptyWorkspaceCard
import com.example.ui.components.ErrorBannerCard
import com.example.ui.components.StatusPill
import com.example.ui.components.formatTimestamp

@Composable
fun TicketsScreen(
    ticketsState: UiState<List<SupportTicket>>,
    aiState: AiOperationState,
    onCreateTicket: (String, String, String, TicketCategory, () -> Unit) -> Unit,
    onTriageTicket: (SupportTicket) -> Unit,
    onResolveTicket: (SupportTicket) -> Unit,
    onDeleteTicket: (SupportTicket) -> Unit,
    onBootstrapStarter: () -> Unit,
    modifier: Modifier = Modifier
) {
    var selectedFilter by rememberSaveable { mutableStateOf<String>("ALL") }
    var showCreateDialog by rememberSaveable { mutableStateOf(false) }

    Scaffold(
        modifier = modifier.fillMaxSize(),
        floatingActionButton = {
            FloatingActionButton(
                onClick = { showCreateDialog = true },
                containerColor = MaterialTheme.colorScheme.primary,
                contentColor = MaterialTheme.colorScheme.onPrimary,
                modifier = Modifier.testTag("create_ticket_fab")
            ) {
                Icon(
                    imageVector = Icons.Filled.Add,
                    contentDescription = "New support ticket"
                )
            }
        }
    ) { innerPadding ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding),
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 88.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            item {
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    val filters = listOf(
                        "ALL" to "All",
                        TicketStatus.OPEN.name to "Open",
                        TicketStatus.AWAITING_APPROVAL.name to "Needs Approval",
                        TicketStatus.TRIAGED.name to "Triaged",
                        TicketStatus.RESOLVED.name to "Resolved"
                    )
                    filters.forEach { (key, label) ->
                        FilterChip(
                            selected = selectedFilter == key,
                            onClick = { selectedFilter = key },
                            label = { Text(label) },
                            modifier = Modifier.testTag("ticket_filter_$key")
                        )
                    }
                }
            }

            when (ticketsState) {
                is UiState.Loading -> {
                    item {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(32.dp),
                            horizontalArrangement = Arrangement.Center
                        ) {
                            CircularProgressIndicator()
                        }
                    }
                }

                is UiState.Error -> {
                    item { ErrorBannerCard(message = ticketsState.message) }
                }

                is UiState.Success -> {
                    val filtered = if (selectedFilter == "ALL") {
                        ticketsState.data
                    } else {
                        ticketsState.data.filter { it.status == selectedFilter }
                    }

                    if (filtered.isEmpty()) {
                        item {
                            EmptyWorkspaceCard(
                                icon = Icons.Filled.ConfirmationNumber,
                                title = if (selectedFilter == "ALL") "No support tickets" else "No matching tickets",
                                subtitle = "Create a support ticket or load the Starter Governance Pack to test Gemini AI triage and escalation.",
                                actionLabel = if (ticketsState.data.isEmpty()) "Load Starter Tickets" else null,
                                actionTestTag = "tickets_bootstrap_button",
                                onActionClick = if (ticketsState.data.isEmpty()) onBootstrapStarter else null
                            )
                        }
                    } else {
                        items(filtered, key = { it.id }) { ticket ->
                            TicketCard(
                                ticket = ticket,
                                isTriaging = aiState.triagingTicketId == ticket.id,
                                anyTriaging = aiState.triagingTicketId != null,
                                onTriage = { onTriageTicket(ticket) },
                                onResolve = { onResolveTicket(ticket) },
                                onDelete = { onDeleteTicket(ticket) }
                            )
                        }
                    }
                }
            }
        }
    }

    if (showCreateDialog) {
        CreateTicketDialog(
            isSubmitting = aiState.isSubmittingMutation,
            onDismiss = { showCreateDialog = false },
            onSubmit = { subject, requester, description, category ->
                onCreateTicket(subject, requester, description, category) {
                    showCreateDialog = false
                }
            }
        )
    }
}

@Composable
private fun TicketCard(
    ticket: SupportTicket,
    isTriaging: Boolean,
    anyTriaging: Boolean,
    onTriage: () -> Unit,
    onResolve: () -> Unit,
    onDelete: () -> Unit
) {
    val status = TicketStatus.fromRaw(ticket.status)
    val priority = TicketPriority.fromRaw(ticket.priority)
    val category = TicketCategory.fromRaw(ticket.category)

    val (statusBg, statusFg) = when (status) {
        TicketStatus.OPEN -> MaterialTheme.colorScheme.surfaceVariant to MaterialTheme.colorScheme.onSurfaceVariant
        TicketStatus.TRIAGED -> MaterialTheme.colorScheme.primaryContainer to MaterialTheme.colorScheme.onPrimaryContainer
        TicketStatus.AWAITING_APPROVAL -> MaterialTheme.colorScheme.tertiaryContainer to MaterialTheme.colorScheme.onTertiaryContainer
        TicketStatus.RESOLVED -> MaterialTheme.colorScheme.secondaryContainer to MaterialTheme.colorScheme.onSecondaryContainer
    }

    val (priorityBg, priorityFg) = when (priority) {
        TicketPriority.URGENT, TicketPriority.HIGH -> MaterialTheme.colorScheme.errorContainer to MaterialTheme.colorScheme.onErrorContainer
        TicketPriority.MEDIUM -> MaterialTheme.colorScheme.tertiaryContainer to MaterialTheme.colorScheme.onTertiaryContainer
        TicketPriority.LOW -> MaterialTheme.colorScheme.surfaceVariant to MaterialTheme.colorScheme.onSurfaceVariant
    }

    Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        shape = RoundedCornerShape(16.dp),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    StatusPill(text = status.label, containerColor = statusBg, contentColor = statusFg)
                    StatusPill(text = priority.label, containerColor = priorityBg, contentColor = priorityFg)
                    StatusPill(
                        text = category.label,
                        containerColor = MaterialTheme.colorScheme.surfaceVariant,
                        contentColor = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                IconButton(
                    onClick = onDelete,
                    modifier = Modifier.testTag("delete_ticket_${ticket.id}")
                ) {
                    Icon(
                        imageVector = Icons.Filled.DeleteOutline,
                        contentDescription = "Delete ticket",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }

            Spacer(modifier = Modifier.height(6.dp))

            Text(
                text = ticket.subject,
                style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.onSurface
            )

            Text(
                text = "From ${ticket.requester} • ${formatTimestamp(ticket.createdAt)}",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )

            Spacer(modifier = Modifier.height(8.dp))

            Text(
                text = ticket.description,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface
            )

            if (!ticket.aiSummary.isNullOrBlank() || !ticket.suggestedReply.isNullOrBlank()) {
                Spacer(modifier = Modifier.height(12.dp))
                Surface(
                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f),
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(modifier = Modifier.padding(12.dp)) {
                        if (!ticket.aiSummary.isNullOrBlank()) {
                            Text(
                                text = "AI TRIAGE SUMMARY",
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.primary
                            )
                            Spacer(modifier = Modifier.height(2.dp))
                            Text(
                                text = ticket.aiSummary,
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurface
                            )
                        }
                        if (!ticket.suggestedReply.isNullOrBlank()) {
                            Spacer(modifier = Modifier.height(8.dp))
                            Text(
                                text = "SUGGESTED POLICY REPLY",
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.secondary
                            )
                            Spacer(modifier = Modifier.height(2.dp))
                            Text(
                                text = ticket.suggestedReply,
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                    }
                }
            }

            if (status != TicketStatus.RESOLVED) {
                Spacer(modifier = Modifier.height(12.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Button(
                        onClick = onTriage,
                        enabled = !anyTriaging,
                        modifier = Modifier
                            .weight(1f)
                            .testTag("triage_ticket_${ticket.id}")
                    ) {
                        if (isTriaging) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(16.dp),
                                color = MaterialTheme.colorScheme.onPrimary,
                                strokeWidth = 2.dp
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("Triaging...")
                        } else {
                            Icon(
                                imageVector = Icons.Filled.AutoAwesome,
                                contentDescription = null,
                                modifier = Modifier.size(16.dp)
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("AI Triage")
                        }
                    }
                    OutlinedButton(
                        onClick = onResolve,
                        enabled = !isTriaging,
                        modifier = Modifier
                            .weight(1f)
                            .testTag("resolve_ticket_${ticket.id}")
                    ) {
                        Icon(
                            imageVector = Icons.Filled.CheckCircle,
                            contentDescription = null,
                            modifier = Modifier.size(16.dp)
                        )
                        Spacer(modifier = Modifier.width(6.dp))
                        Text("Resolve")
                    }
                }
            }
        }
    }
}

@Composable
private fun CreateTicketDialog(
    isSubmitting: Boolean,
    onDismiss: () -> Unit,
    onSubmit: (String, String, String, TicketCategory) -> Unit
) {
    var subject by rememberSaveable { mutableStateOf("") }
    var requester by rememberSaveable { mutableStateOf("") }
    var description by rememberSaveable { mutableStateOf("") }
    var category by rememberSaveable { mutableStateOf(TicketCategory.BILLING) }

    val canSubmit = !isSubmitting &&
        subject.trim().length >= 3 &&
        requester.trim().length >= 2 &&
        description.trim().length >= 5

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("New Support Ticket") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = subject,
                    onValueChange = { subject = it },
                    label = { Text("Subject") },
                    singleLine = true,
                    modifier = Modifier
                        .fillMaxWidth()
                        .testTag("ticket_subject_input")
                )
                OutlinedTextField(
                    value = requester,
                    onValueChange = { requester = it },
                    label = { Text("Requester (name or email)") },
                    singleLine = true,
                    modifier = Modifier
                        .fillMaxWidth()
                        .testTag("ticket_requester_input")
                )
                OutlinedTextField(
                    value = description,
                    onValueChange = { description = it },
                    label = { Text("Request details") },
                    minLines = 3,
                    maxLines = 5,
                    modifier = Modifier
                        .fillMaxWidth()
                        .testTag("ticket_description_input")
                )
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    TicketCategory.entries.forEach { cat ->
                        FilterChip(
                            selected = category == cat,
                            onClick = { category = cat },
                            label = { Text(cat.label) },
                            modifier = Modifier.testTag("ticket_category_${cat.name}")
                        )
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = { onSubmit(subject, requester, description, category) },
                enabled = canSubmit,
                modifier = Modifier.testTag("confirm_create_ticket_button")
            ) {
                Text(if (isSubmitting) "Saving..." else "Create Ticket")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("Cancel")
            }
        }
    )
}
