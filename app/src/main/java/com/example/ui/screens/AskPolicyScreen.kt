package com.example.ui.screens

import androidx.compose.animation.AnimatedVisibility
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
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.ThumbDown
import androidx.compose.material.icons.filled.ThumbUp
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import com.example.data.FeedbackRating
import com.example.data.PolicyDoc
import com.example.data.PolicyInteraction
import com.example.ui.AiOperationState
import com.example.ui.UiState
import com.example.ui.components.EmptyWorkspaceCard
import com.example.ui.components.ErrorBannerCard
import com.example.ui.components.StatusPill
import com.example.ui.components.formatTimestamp

@Composable
fun AskPolicyScreen(
    policiesState: UiState<List<PolicyDoc>>,
    interactionsState: UiState<List<PolicyInteraction>>,
    aiState: AiOperationState,
    onAskQuestion: (String) -> Unit,
    onRateInteraction: (String, FeedbackRating) -> Unit,
    onBootstrapStarter: () -> Unit,
    modifier: Modifier = Modifier
) {
    var questionInput by rememberSaveable { mutableStateOf("") }
    val policies = (policiesState as? UiState.Success)?.data.orEmpty()

    LazyColumn(
        modifier = modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        item {
            Card(
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                shape = RoundedCornerShape(18.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Icon(
                                imageVector = Icons.Filled.AutoAwesome,
                                contentDescription = null,
                                tint = MaterialTheme.colorScheme.primary,
                                modifier = Modifier.size(20.dp)
                            )
                            Text(
                                text = "Ask PolicyDesk AI",
                                style = MaterialTheme.typography.titleMedium
                            )
                        }
                        StatusPill(
                            text = "${policies.size} policies active",
                            containerColor = if (policies.isEmpty()) {
                                MaterialTheme.colorScheme.tertiaryContainer
                            } else {
                                MaterialTheme.colorScheme.secondaryContainer
                            },
                            contentColor = if (policies.isEmpty()) {
                                MaterialTheme.colorScheme.onTertiaryContainer
                            } else {
                                MaterialTheme.colorScheme.onSecondaryContainer
                            }
                        )
                    }

                    Spacer(modifier = Modifier.height(10.dp))

                    OutlinedTextField(
                        value = questionInput,
                        onValueChange = { questionInput = it },
                        label = { Text("Ask about refunds, PII access, travel limits, or SLAs") },
                        minLines = 2,
                        maxLines = 4,
                        enabled = !aiState.isAskingQa,
                        modifier = Modifier
                            .fillMaxWidth()
                            .testTag("qa_question_input")
                    )

                    Spacer(modifier = Modifier.height(10.dp))

                    Row(
                        modifier = Modifier.horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        val quickPrompts = listOf(
                            "When is Finance approval needed for refunds?",
                            "What are the rules for prod PII access?",
                            "What is our daily meal expense limit?"
                        )
                        quickPrompts.forEachIndexed { idx, sample ->
                            AssistChip(
                                onClick = { questionInput = sample },
                                label = { Text(sample, maxLines = 1) },
                                modifier = Modifier.testTag("qa_quick_prompt_$idx")
                            )
                        }
                    }

                    Spacer(modifier = Modifier.height(12.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        if (policies.isEmpty()) {
                            OutlinedButton(
                                onClick = onBootstrapStarter,
                                enabled = !aiState.isBootstrapping,
                                modifier = Modifier.testTag("bootstrap_starter_button")
                            ) {
                                if (aiState.isBootstrapping) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(16.dp),
                                        strokeWidth = 2.dp
                                    )
                                    Spacer(modifier = Modifier.width(6.dp))
                                }
                                Text("Load Starter Policies")
                            }
                        } else {
                            Spacer(modifier = Modifier.width(1.dp))
                        }

                        Button(
                            onClick = {
                                val submitted = questionInput
                                onAskQuestion(submitted)
                                questionInput = ""
                            },
                            enabled = !aiState.isAskingQa && questionInput.trim().length >= 2,
                            modifier = Modifier.testTag("ask_policy_submit_button")
                        ) {
                            if (aiState.isAskingQa) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(18.dp),
                                    color = MaterialTheme.colorScheme.onPrimary,
                                    strokeWidth = 2.dp
                                )
                                Spacer(modifier = Modifier.width(8.dp))
                                Text("Answering...")
                            } else {
                                Icon(
                                    imageVector = Icons.AutoMirrored.Filled.Send,
                                    contentDescription = null,
                                    modifier = Modifier.size(18.dp)
                                )
                                Spacer(modifier = Modifier.width(6.dp))
                                Text("Ask Gemini")
                            }
                        }
                    }

                    if (aiState.qaError != null) {
                        Spacer(modifier = Modifier.height(10.dp))
                        ErrorBannerCard(message = aiState.qaError)
                    }
                }
            }
        }

        item {
            AnimatedVisibility(visible = aiState.isAskingQa) {
                Card(
                    colors = CardDefaults.cardColors(
                        containerColor = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f)
                    ),
                    shape = RoundedCornerShape(16.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(modifier = Modifier.padding(16.dp)) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(16.dp),
                                strokeWidth = 2.dp
                            )
                            Text(
                                text = "Streaming policy response...",
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.primary
                            )
                        }
                        if (aiState.streamingAnswer.isNotBlank()) {
                            Spacer(modifier = Modifier.height(8.dp))
                            Text(
                                text = aiState.streamingAnswer,
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurface
                            )
                        }
                    }
                }
            }
        }

        when (interactionsState) {
            is UiState.Loading -> {
                item {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(24.dp),
                        horizontalArrangement = Arrangement.Center
                    ) {
                        CircularProgressIndicator()
                    }
                }
            }

            is UiState.Error -> {
                item { ErrorBannerCard(message = interactionsState.message) }
            }

            is UiState.Success -> {
                val interactions = interactionsState.data
                if (interactions.isEmpty() && !aiState.isAskingQa) {
                    item {
                        EmptyWorkspaceCard(
                            icon = Icons.Filled.Description,
                            title = "No Q&A history yet",
                            subtitle = if (policies.isEmpty()) {
                                "Load the Starter Policies pack or create a policy in the Policies tab, then ask Gemini any compliance or support question."
                            } else {
                                "Ask a question above to get a policy-grounded answer with inline citations."
                            },
                            actionLabel = if (policies.isEmpty()) "Load Starter Workspace" else null,
                            actionTestTag = "empty_bootstrap_button",
                            onActionClick = if (policies.isEmpty()) onBootstrapStarter else null
                        )
                    }
                } else {
                    item {
                        Text(
                            text = "Recent Policy Answers",
                            style = MaterialTheme.typography.titleSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(top = 4.dp)
                        )
                    }
                    items(interactions, key = { it.id }) { interaction ->
                        InteractionCard(
                            interaction = interaction,
                            onRate = { rating -> onRateInteraction(interaction.id, rating) }
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun InteractionCard(
    interaction: PolicyInteraction,
    onRate: (FeedbackRating) -> Unit
) {
    val currentRating = FeedbackRating.fromRaw(interaction.feedbackRating)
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
                Text(
                    text = interaction.question,
                    style = MaterialTheme.typography.titleSmall,
                    color = MaterialTheme.colorScheme.onSurface,
                    modifier = Modifier.weight(1f)
                )
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = formatTimestamp(interaction.createdAt),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }

            Spacer(modifier = Modifier.height(8.dp))

            Text(
                text = interaction.answer,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface
            )

            if (interaction.citedPolicyTitles.isNotEmpty()) {
                Spacer(modifier = Modifier.height(10.dp))
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    interaction.citedPolicyTitles.forEach { title ->
                        Surface(
                            color = MaterialTheme.colorScheme.secondaryContainer,
                            shape = RoundedCornerShape(8.dp)
                        ) {
                            Text(
                                text = title,
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.onSecondaryContainer,
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                            )
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(10.dp))

            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Text(
                    text = "Was this accurate?",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                FilterChip(
                    selected = currentRating == FeedbackRating.HELPFUL,
                    onClick = { onRate(FeedbackRating.HELPFUL) },
                    label = { Text("Helpful") },
                    leadingIcon = {
                        Icon(
                            imageVector = Icons.Filled.ThumbUp,
                            contentDescription = "Mark helpful",
                            modifier = Modifier.size(16.dp)
                        )
                    },
                    modifier = Modifier.testTag("rate_helpful_${interaction.id}")
                )
                FilterChip(
                    selected = currentRating == FeedbackRating.NEEDS_REVIEW,
                    onClick = { onRate(FeedbackRating.NEEDS_REVIEW) },
                    label = { Text("Review") },
                    leadingIcon = {
                        Icon(
                            imageVector = Icons.Filled.ThumbDown,
                            contentDescription = "Flag for review",
                            modifier = Modifier.size(16.dp)
                        )
                    },
                    modifier = Modifier.testTag("rate_review_${interaction.id}")
                )
            }
        }
    }
}
