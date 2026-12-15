package com.example.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Logout
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.ConfirmationNumber
import androidx.compose.material.icons.filled.Gavel
import androidx.compose.material.icons.filled.MenuBook
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.ConfirmationNumber
import androidx.compose.material.icons.outlined.Gavel
import androidx.compose.material.icons.outlined.MenuBook
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.credentials.CredentialManager
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.R
import com.example.data.ActionStatus
import com.example.ui.auth.signOutUser
import com.example.ui.screens.ApprovalsScreen
import com.example.ui.screens.AskPolicyScreen
import com.example.ui.screens.PoliciesScreen
import com.example.ui.screens.TicketsScreen

private enum class PolicyDeskTab(
    val labelRes: Int,
    val selectedIcon: ImageVector,
    val unselectedIcon: ImageVector,
    val testTag: String
) {
    ASK(R.string.nav_ask, Icons.Filled.AutoAwesome, Icons.Outlined.AutoAwesome, "nav_ask"),
    TICKETS(R.string.nav_tickets, Icons.Filled.ConfirmationNumber, Icons.Outlined.ConfirmationNumber, "nav_tickets"),
    APPROVALS(R.string.nav_approvals, Icons.Filled.Gavel, Icons.Outlined.Gavel, "nav_approvals"),
    POLICIES(R.string.nav_policies, Icons.Filled.MenuBook, Icons.Outlined.MenuBook, "nav_policies")
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PolicyDeskApp(
    viewModel: PolicyDeskViewModel,
    userEmail: String
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val credentialManager = remember(context) { CredentialManager.create(context) }

    val policiesState by viewModel.policiesState.collectAsStateWithLifecycle()
    val ticketsState by viewModel.ticketsState.collectAsStateWithLifecycle()
    val pendingActionsState by viewModel.pendingActionsState.collectAsStateWithLifecycle()
    val interactionsState by viewModel.interactionsState.collectAsStateWithLifecycle()
    val auditLogsState by viewModel.auditLogsState.collectAsStateWithLifecycle()
    val evalsState by viewModel.evalsState.collectAsStateWithLifecycle()
    val aiState by viewModel.aiState.collectAsStateWithLifecycle()

    var selectedTabIndex by rememberSaveable { mutableIntStateOf(0) }
    var showAccountMenu by remember { mutableStateOf(false) }
    val snackbarHostState = remember { SnackbarHostState() }

    val pendingApprovalCount = (pendingActionsState as? UiState.Success)?.data
        ?.count { it.status == ActionStatus.PENDING.name } ?: 0

    LaunchedEffect(aiState.bannerMessage) {
        val msg = aiState.bannerMessage
        if (msg != null) {
            snackbarHostState.showSnackbar(msg)
            viewModel.dismissBanner()
        }
    }

    BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
        val useRail = maxWidth >= 600.dp

        Scaffold(
            contentWindowInsets = WindowInsets.safeDrawing,
            snackbarHost = { SnackbarHost(hostState = snackbarHostState) },
            topBar = {
                TopAppBar(
                    colors = TopAppBarDefaults.topAppBarColors(
                        containerColor = MaterialTheme.colorScheme.surface
                    ),
                    title = {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(10.dp)
                        ) {
                            Surface(
                                color = MaterialTheme.colorScheme.primary,
                                shape = MaterialTheme.shapes.small,
                                modifier = Modifier.size(32.dp)
                            ) {
                                Box(contentAlignment = Alignment.Center) {
                                    Icon(
                                        imageVector = Icons.Filled.Shield,
                                        contentDescription = null,
                                        tint = MaterialTheme.colorScheme.onPrimary,
                                        modifier = Modifier.size(18.dp)
                                    )
                                }
                            }
                            Column {
                                Text(
                                    text = stringResource(R.string.app_name),
                                    style = MaterialTheme.typography.titleMedium
                                )
                                Text(
                                    text = userEmail.ifBlank { "Workspace" },
                                    style = MaterialTheme.typography.labelSmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                        }
                    },
                    actions = {
                        Box {
                            IconButton(
                                onClick = { showAccountMenu = true },
                                modifier = Modifier.testTag("account_menu_button")
                            ) {
                                Icon(
                                    imageVector = Icons.AutoMirrored.Filled.Logout,
                                    contentDescription = "Account options"
                                )
                            }
                            DropdownMenu(
                                expanded = showAccountMenu,
                                onDismissRequest = { showAccountMenu = false }
                            ) {
                                DropdownMenuItem(
                                    text = { Text(stringResource(R.string.sign_out)) },
                                    leadingIcon = {
                                        Icon(
                                            imageVector = Icons.AutoMirrored.Filled.Logout,
                                            contentDescription = null
                                        )
                                    },
                                    onClick = {
                                        showAccountMenu = false
                                        signOutUser(credentialManager, scope)
                                    },
                                    modifier = Modifier.testTag("sign_out_menu_item")
                                )
                            }
                        }
                    }
                )
            },
            bottomBar = {
                if (!useRail) {
                    NavigationBar(windowInsets = WindowInsets.navigationBars) {
                        PolicyDeskTab.entries.forEachIndexed { index, tab ->
                            val selected = selectedTabIndex == index
                            NavigationBarItem(
                                selected = selected,
                                onClick = { selectedTabIndex = index },
                                icon = {
                                    BadgedBox(
                                        badge = {
                                            if (tab == PolicyDeskTab.APPROVALS && pendingApprovalCount > 0) {
                                                Badge { Text("$pendingApprovalCount") }
                                            }
                                        }
                                    ) {
                                        Icon(
                                            imageVector = if (selected) tab.selectedIcon else tab.unselectedIcon,
                                            contentDescription = stringResource(tab.labelRes)
                                        )
                                    }
                                },
                                label = { Text(stringResource(tab.labelRes)) },
                                modifier = Modifier.testTag(tab.testTag)
                            )
                        }
                    }
                }
            }
        ) { innerPadding ->
            Row(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding)
            ) {
                if (useRail) {
                    NavigationRail(modifier = Modifier.fillMaxHeight()) {
                        PolicyDeskTab.entries.forEachIndexed { index, tab ->
                            val selected = selectedTabIndex == index
                            NavigationRailItem(
                                selected = selected,
                                onClick = { selectedTabIndex = index },
                                icon = {
                                    BadgedBox(
                                        badge = {
                                            if (tab == PolicyDeskTab.APPROVALS && pendingApprovalCount > 0) {
                                                Badge { Text("$pendingApprovalCount") }
                                            }
                                        }
                                    ) {
                                        Icon(
                                            imageVector = if (selected) tab.selectedIcon else tab.unselectedIcon,
                                            contentDescription = stringResource(tab.labelRes)
                                        )
                                    }
                                },
                                label = { Text(stringResource(tab.labelRes)) },
                                modifier = Modifier.testTag("${tab.testTag}_rail")
                            )
                        }
                    }
                }

                Box(
                    modifier = Modifier.fillMaxSize(),
                    contentAlignment = Alignment.TopCenter
                ) {
                    Box(
                        modifier = Modifier
                            .widthIn(max = 840.dp)
                            .fillMaxSize()
                    ) {
                        when (PolicyDeskTab.entries[selectedTabIndex]) {
                            PolicyDeskTab.ASK -> AskPolicyScreen(
                                policiesState = policiesState,
                                interactionsState = interactionsState,
                                aiState = aiState,
                                onAskQuestion = viewModel::askPolicyQuestion,
                                onRateInteraction = viewModel::rateInteraction,
                                onBootstrapStarter = viewModel::bootstrapStarterWorkspace
                            )

                            PolicyDeskTab.TICKETS -> TicketsScreen(
                                ticketsState = ticketsState,
                                aiState = aiState,
                                onCreateTicket = viewModel::createTicket,
                                onTriageTicket = viewModel::triageTicketWithAi,
                                onResolveTicket = viewModel::resolveTicket,
                                onDeleteTicket = viewModel::deleteTicket,
                                onBootstrapStarter = viewModel::bootstrapStarterWorkspace
                            )

                            PolicyDeskTab.APPROVALS -> ApprovalsScreen(
                                actionsState = pendingActionsState,
                                auditLogsState = auditLogsState,
                                aiState = aiState,
                                onDecideAction = viewModel::decidePendingAction
                            )

                            PolicyDeskTab.POLICIES -> PoliciesScreen(
                                policiesState = policiesState,
                                evalsState = evalsState,
                                aiState = aiState,
                                onSavePolicy = viewModel::savePolicy,
                                onDeletePolicy = viewModel::deletePolicy,
                                onCreateEval = viewModel::createGoldenEval,
                                onRunEval = viewModel::runGoldenEval,
                                onDeleteEval = viewModel::deleteGoldenEval,
                                onBootstrapStarter = viewModel::bootstrapStarterWorkspace
                            )
                        }
                    }
                }
            }
        }
    }
}
