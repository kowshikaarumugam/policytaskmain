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
import androidx.compose.material.icons.automirrored.filled.FactCheck
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.MenuBook
import androidx.compose.material.icons.filled.PlayArrow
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
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import com.example.data.EvalStatus
import com.example.data.GoldenEval
import com.example.data.PolicyCategory
import com.example.data.PolicyDoc
import com.example.ui.AiOperationState
import com.example.ui.UiState
import com.example.ui.components.EmptyWorkspaceCard
import com.example.ui.components.ErrorBannerCard
import com.example.ui.components.StatusPill
import com.example.ui.components.formatTimestamp

@Composable
fun PoliciesScreen(
    policiesState: UiState<List<PolicyDoc>>,
    evalsState: UiState<List<GoldenEval>>,
    aiState: AiOperationState,
    onSavePolicy: (String?, String, PolicyCategory, String, String, () -> Unit) -> Unit,
    onDeletePolicy: (PolicyDoc) -> Unit,
    onCreateEval: (String, String, () -> Unit) -> Unit,
    onRunEval: (GoldenEval) -> Unit,
    onDeleteEval: (GoldenEval) -> Unit,
    onBootstrapStarter: () -> Unit,
    modifier: Modifier = Modifier
) {
    var selectedTab by rememberSaveable { mutableIntStateOf(0) }
    var editingPolicy by remember { mutableStateOf<PolicyDoc?>(null) }
    var showPolicyDialog by rememberSaveable { mutableStateOf(false) }
    var showEvalDialog by rememberSaveable { mutableStateOf(false) }

    Scaffold(
        modifier = modifier.fillMaxSize(),
        floatingActionButton = {
            FloatingActionButton(
                onClick = {
                    if (selectedTab == 0) {
                        editingPolicy = null
                        showPolicyDialog = true
                    } else {
                        showEvalDialog = true
                    }
                },
                containerColor = MaterialTheme.colorScheme.primary,
                contentColor = MaterialTheme.colorScheme.onPrimary,
                modifier = Modifier.testTag("policies_fab")
            ) {
                Icon(
                    imageVector = Icons.Filled.Add,
                    contentDescription = if (selectedTab == 0) "Add policy" else "Add golden eval"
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
                SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
                    SegmentedButton(
                        selected = selectedTab == 0,
                        onClick = { selectedTab = 0 },
                        shape = SegmentedButtonDefaults.itemShape(index = 0, count = 2),
                        modifier = Modifier.testTag("policies_tab_docs")
                    ) {
                        Text("Policy Library")
                    }
                    SegmentedButton(
                        selected = selectedTab == 1,
                        onClick = { selectedTab = 1 },
                        shape = SegmentedButtonDefaults.itemShape(index = 1, count = 2),
                        modifier = Modifier.testTag("policies_tab_evals")
                    ) {
                        Text("Golden Evals")
                    }
                }
            }

            if (selectedTab == 0) {
                when (policiesState) {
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
                        item { ErrorBannerCard(message = policiesState.message) }
                    }

                    is UiState.Success -> {
                        if (policiesState.data.isEmpty()) {
                            item {
                                EmptyWorkspaceCard(
                                    icon = Icons.Filled.MenuBook,
                                    title = "No policy documents yet",
                                    subtitle = "Add your organization's security, HR, or billing policies, or load the Starter Governance Pack.",
                                    actionLabel = "Load Starter Pack",
                                    actionTestTag = "policies_bootstrap_button",
                                    onActionClick = onBootstrapStarter
                                )
                            }
                        } else {
                            items(policiesState.data, key = { it.id }) { policy ->
                                PolicyCard(
                                    policy = policy,
                                    onEdit = {
                                        editingPolicy = policy
                                        showPolicyDialog = true
                                    },
                                    onDelete = { onDeletePolicy(policy) }
                                )
                            }
                        }
                    }
                }
            } else {
                when (evalsState) {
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
                        item { ErrorBannerCard(message = evalsState.message) }
                    }

                    is UiState.Success -> {
                        if (evalsState.data.isEmpty()) {
                            item {
                                EmptyWorkspaceCard(
                                    icon = Icons.AutoMirrored.Filled.FactCheck,
                                    title = "No golden eval questions",
                                    subtitle = "Add benchmark questions to test how accurately Gemini cites and answers from your policies."
                                )
                            }
                        } else {
                            items(evalsState.data, key = { it.id }) { evalItem ->
                                GoldenEvalCard(
                                    evalItem = evalItem,
                                    isRunning = aiState.runningEvalId == evalItem.id,
                                    anyRunning = aiState.runningEvalId != null,
                                    onRun = { onRunEval(evalItem) },
                                    onDelete = { onDeleteEval(evalItem) }
                                )
                            }
                        }
                    }
                }
            }
        }
    }

    if (showPolicyDialog) {
        PolicyEditorDialog(
            existing = editingPolicy,
            isSubmitting = aiState.isSubmittingMutation,
            onDismiss = { showPolicyDialog = false },
            onSave = { title, category, version, content ->
                onSavePolicy(editingPolicy?.id, title, category, version, content) {
                    showPolicyDialog = false
                }
            }
        )
    }

    if (showEvalDialog) {
        CreateEvalDialog(
            isSubmitting = aiState.isSubmittingMutation,
            onDismiss = { showEvalDialog = false },
            onCreate = { question, expectedTopic ->
                onCreateEval(question, expectedTopic) {
                    showEvalDialog = false
                }
            }
        )
    }
}

@Composable
private fun PolicyCard(
    policy: PolicyDoc,
    onEdit: () -> Unit,
    onDelete: () -> Unit
) {
    val category = PolicyCategory.fromRaw(policy.category)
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
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    StatusPill(
                        text = category.label,
                        containerColor = MaterialTheme.colorScheme.primaryContainer,
                        contentColor = MaterialTheme.colorScheme.onPrimaryContainer
                    )
                    StatusPill(
                        text = policy.version,
                        containerColor = MaterialTheme.colorScheme.surfaceVariant,
                        contentColor = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Row {
                    IconButton(
                        onClick = onEdit,
                        modifier = Modifier.testTag("edit_policy_${policy.id}")
                    ) {
                        Icon(
                            imageVector = Icons.Filled.Edit,
                            contentDescription = "Edit policy"
                        )
                    }
                    IconButton(
                        onClick = onDelete,
                        modifier = Modifier.testTag("delete_policy_${policy.id}")
                    ) {
                        Icon(
                            imageVector = Icons.Filled.DeleteOutline,
                            contentDescription = "Delete policy",
                            tint = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
            }

            Spacer(modifier = Modifier.height(6.dp))

            Text(
                text = policy.title,
                style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.onSurface
            )
            Text(
                text = "Updated ${formatTimestamp(policy.updatedAt ?: policy.createdAt)}",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )

            Spacer(modifier = Modifier.height(8.dp))

            Text(
                text = policy.content,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface
            )
        }
    }
}

@Composable
private fun GoldenEvalCard(
    evalItem: GoldenEval,
    isRunning: Boolean,
    anyRunning: Boolean,
    onRun: () -> Unit,
    onDelete: () -> Unit
) {
    val status = EvalStatus.fromRaw(evalItem.evalStatus)
    val (statusBg, statusFg) = when (status) {
        EvalStatus.NOT_RUN -> MaterialTheme.colorScheme.surfaceVariant to MaterialTheme.colorScheme.onSurfaceVariant
        EvalStatus.PASSED -> MaterialTheme.colorScheme.secondaryContainer to MaterialTheme.colorScheme.onSecondaryContainer
        EvalStatus.NEEDS_WORK -> MaterialTheme.colorScheme.errorContainer to MaterialTheme.colorScheme.onErrorContainer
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
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    StatusPill(text = status.label, containerColor = statusBg, contentColor = statusFg)
                    if (status != EvalStatus.NOT_RUN) {
                        StatusPill(
                            text = "${evalItem.lastScore}/100",
                            containerColor = MaterialTheme.colorScheme.primaryContainer,
                            contentColor = MaterialTheme.colorScheme.onPrimaryContainer
                        )
                    }
                }
                IconButton(
                    onClick = onDelete,
                    modifier = Modifier.testTag("delete_eval_${evalItem.id}")
                ) {
                    Icon(
                        imageVector = Icons.Filled.DeleteOutline,
                        contentDescription = "Delete eval",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }

            Spacer(modifier = Modifier.height(6.dp))

            Text(
                text = evalItem.question,
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface
            )
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = "Expected rule: ${evalItem.expectedTopic}",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )

            if (!evalItem.lastAnswer.isNullOrBlank()) {
                Spacer(modifier = Modifier.height(10.dp))
                Surface(
                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f),
                    shape = RoundedCornerShape(10.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(modifier = Modifier.padding(10.dp)) {
                        Text(
                            text = evalItem.lastAnswer,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurface
                        )
                        if (!evalItem.rationale.isNullOrBlank()) {
                            Spacer(modifier = Modifier.height(4.dp))
                            Text(
                                text = "Grader: ${evalItem.rationale}",
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.primary
                            )
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(12.dp))

            Button(
                onClick = onRun,
                enabled = !anyRunning,
                modifier = Modifier
                    .fillMaxWidth()
                    .testTag("run_eval_${evalItem.id}")
            ) {
                if (isRunning) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(16.dp),
                        color = MaterialTheme.colorScheme.onPrimary,
                        strokeWidth = 2.dp
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    Text("Running Gemini Eval...")
                } else {
                    Icon(
                        imageVector = Icons.Filled.PlayArrow,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp)
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    Text("Run Eval")
                }
            }
        }
    }
}

@Composable
private fun PolicyEditorDialog(
    existing: PolicyDoc?,
    isSubmitting: Boolean,
    onDismiss: () -> Unit,
    onSave: (String, PolicyCategory, String, String) -> Unit
) {
    var title by rememberSaveable(existing?.id) { mutableStateOf(existing?.title.orEmpty()) }
    var version by rememberSaveable(existing?.id) { mutableStateOf(existing?.version ?: "v1.0") }
    var content by rememberSaveable(existing?.id) { mutableStateOf(existing?.content.orEmpty()) }
    var category by rememberSaveable(existing?.id) {
        mutableStateOf(PolicyCategory.fromRaw(existing?.category))
    }

    val canSave = !isSubmitting &&
        title.trim().length >= 3 &&
        version.trim().isNotEmpty() &&
        content.trim().length >= 10

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(if (existing == null) "Publish Policy" else "Edit Policy") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = title,
                    onValueChange = { title = it },
                    label = { Text("Policy Title") },
                    singleLine = true,
                    modifier = Modifier
                        .fillMaxWidth()
                        .testTag("policy_title_input")
                )
                OutlinedTextField(
                    value = version,
                    onValueChange = { version = it },
                    label = { Text("Version (e.g. v1.0)") },
                    singleLine = true,
                    modifier = Modifier
                        .fillMaxWidth()
                        .testTag("policy_version_input")
                )
                OutlinedTextField(
                    value = content,
                    onValueChange = { content = it },
                    label = { Text("Policy Rules & Guidance") },
                    minLines = 4,
                    maxLines = 7,
                    modifier = Modifier
                        .fillMaxWidth()
                        .testTag("policy_content_input")
                )
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    PolicyCategory.entries.forEach { cat ->
                        FilterChip(
                            selected = category == cat,
                            onClick = { category = cat },
                            label = { Text(cat.label) },
                            modifier = Modifier.testTag("policy_cat_${cat.name}")
                        )
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = { onSave(title, category, version, content) },
                enabled = canSave,
                modifier = Modifier.testTag("confirm_save_policy_button")
            ) {
                Text(if (isSubmitting) "Saving..." else "Save Policy")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("Cancel")
            }
        }
    )
}

@Composable
private fun CreateEvalDialog(
    isSubmitting: Boolean,
    onDismiss: () -> Unit,
    onCreate: (String, String) -> Unit
) {
    var question by rememberSaveable { mutableStateOf("") }
    var expectedTopic by rememberSaveable { mutableStateOf("") }
    val canCreate = !isSubmitting && question.trim().length >= 5 && expectedTopic.trim().length >= 2

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("New Golden Eval") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = question,
                    onValueChange = { question = it },
                    label = { Text("Benchmark Question") },
                    minLines = 2,
                    maxLines = 4,
                    modifier = Modifier
                        .fillMaxWidth()
                        .testTag("eval_question_input")
                )
                OutlinedTextField(
                    value = expectedTopic,
                    onValueChange = { expectedTopic = it },
                    label = { Text("Expected Policy Rule / Key Fact") },
                    minLines = 2,
                    maxLines = 3,
                    modifier = Modifier
                        .fillMaxWidth()
                        .testTag("eval_expected_input")
                )
            }
        },
        confirmButton = {
            Button(
                onClick = { onCreate(question, expectedTopic) },
                enabled = canCreate,
                modifier = Modifier.testTag("confirm_create_eval_button")
            ) {
                Text(if (isSubmitting) "Adding..." else "Add Eval")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("Cancel")
            }
        }
    )
}
