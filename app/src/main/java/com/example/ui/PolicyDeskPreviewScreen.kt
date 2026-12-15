package com.example.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.HelpOutline
import androidx.compose.material.icons.filled.AccountCircle
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.ConfirmationNumber
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Security
import androidx.compose.material.icons.filled.VerifiedUser
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import java.security.MessageDigest

private data class DemoUser(
    val id: String,
    val tenantId: String,
    val name: String,
    val email: String,
    val department: String,
    val role: String
)

private data class DemoSection(
    val title: String,
    val text: String
)

private data class DemoDocument(
    val tenantId: String,
    val id: String,
    val title: String,
    val department: String,
    val restricted: Boolean,
    val sections: List<DemoSection>
)

private data class DemoTicket(
    val id: String,
    val tenantId: String,
    val title: String,
    val description: String,
    val requester: String,
    val department: String
)

private data class DemoAuditEntry(
    val seq: Int,
    val tenantId: String,
    val actorId: String,
    val action: String,
    val detail: String,
    val prevHash: String,
    val rowHash: String
)

private enum class PreviewTab(
    val label: String,
    val icon: ImageVector,
    val tag: String
) {
    ASK("Ask", Icons.AutoMirrored.Filled.HelpOutline, "tab_ask"),
    HELPDESK("Helpdesk", Icons.Filled.ConfirmationNumber, "tab_helpdesk"),
    MY_DATA("My data", Icons.Filled.Person, "tab_my_data"),
    AUDIT("Audit", Icons.Filled.Security, "tab_audit")
}

private val DEMO_USERS = listOf(
    DemoUser("asha", "acme", "Asha", "asha@acme.example", "Engineering", "employee"),
    DemoUser("ravi", "acme", "Ravi", "ravi@acme.example", "HR", "admin"),
    DemoUser("mia", "globex", "Mia", "mia@globex.example", "HR", "admin")
)

private val DEMO_DOCS = listOf(
    DemoDocument(
        tenantId = "acme",
        id = "doc-leave",
        title = "Leave Policy",
        department = "General",
        restricted = false,
        sections = listOf(
            DemoSection("Annual leave", "Every employee gets 24 days of paid annual leave in a calendar year."),
            DemoSection("Sick leave", "Employees get 10 days of paid sick leave a year. A doctor's note is needed after 3 days.")
        )
    ),
    DemoDocument(
        tenantId = "acme",
        id = "doc-eng",
        title = "On-Call Playbook",
        department = "Engineering",
        restricted = false,
        sections = listOf(
            DemoSection("Rotation", "Engineering on-call rotations last 7 days with handoff every Monday at 10:00.")
        )
    ),
    DemoDocument(
        tenantId = "acme",
        id = "doc-conduct",
        title = "Code of Conduct",
        department = "General",
        restricted = false,
        sections = listOf(
            DemoSection("Gifts", "Gifts worth more than 50 USD must be reported to your manager."),
            DemoSection("Conflict of interest", "Tell your manager before taking any outside work.")
        )
    ),
    DemoDocument(
        tenantId = "acme",
        id = "doc-salary",
        title = "Salary Bands",
        department = "HR",
        restricted = true,
        sections = listOf(
            DemoSection("Band E3", "Band E3 salary range is 40,000 to 55,000 USD a year.")
        )
    ),
    DemoDocument(
        tenantId = "globex",
        id = "doc-globex-leave",
        title = "Globex Leave Policy",
        department = "General",
        restricted = false,
        sections = listOf(
            DemoSection("Annual leave", "Globex employees receive 18 days of paid annual leave per year.")
        )
    )
)

private val STOP_WORDS = setOf(
    "a", "an", "and", "are", "can", "company", "do", "does", "for", "get",
    "how", "i", "in", "is", "it", "many", "my", "of", "on", "or", "policy",
    "the", "to", "what", "when", "where", "who", "you"
)

private const val GENESIS_HASH = "0000000000000000000000000000000000000000000000000000000000000000"

private fun sha256(input: String): String {
    val digest = MessageDigest.getInstance("SHA-256").digest(input.toByteArray(Charsets.UTF_8))
    return digest.joinToString("") { "%02x".format(it) }
}

private fun auditHash(prevHash: String, tenantId: String, actorId: String, action: String, detail: String): String =
    sha256("$prevHash|$tenantId|$actorId|$action|$detail")

private fun tokenize(text: String): List<String> =
    text.lowercase()
        .replace(Regex("[^a-z0-9\\s]"), " ")
        .split(Regex("\\s+"))
        .filter { it.length > 1 && it !in STOP_WORDS }

private fun canReadDoc(user: DemoUser, doc: DemoDocument): Boolean {
    if (doc.tenantId != user.tenantId) return false
    if (user.role == "admin") return true
    if (doc.department == "General" && !doc.restricted) return true
    return doc.department == user.department
}

private fun findBestSection(question: String, docs: List<DemoDocument>): Pair<DemoDocument, DemoSection>? {
    val qTokens = tokenize(question)
    if (qTokens.isEmpty()) return null
    var bestScore = 0
    var bestMatch: Pair<DemoDocument, DemoSection>? = null
    for (doc in docs) {
        val docTokens = tokenize(doc.title).toSet()
        for (sec in doc.sections) {
            val secTokens = tokenize(sec.title).toSet()
            val bodyTokens = tokenize(sec.text).toSet()
            var score = 0
            for (tok in qTokens) {
                if (tok in secTokens) score += 3
                if (tok in bodyTokens) score += 2
                if (tok in docTokens) score += 1
            }
            if (score > bestScore) {
                bestScore = score
                bestMatch = doc to sec
            }
        }
    }
    return if (bestScore >= 2) bestMatch else null
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PolicyDeskPreviewScreen() {
    var selectedUser by remember { mutableStateOf(DEMO_USERS.first()) }
    var userMenuOpen by remember { mutableStateOf(false) }
    var signedOut by rememberSaveable { mutableStateOf(false) }
    var selectedTabIndex by rememberSaveable { mutableIntStateOf(0) }

    var question by rememberSaveable { mutableStateOf("How many days of annual leave do I get?") }
    var answerText by rememberSaveable { mutableStateOf<String?>(null) }
    var sourceLabel by rememberSaveable { mutableStateOf<String?>(null) }
    var canRaiseTicket by rememberSaveable { mutableStateOf(false) }
    var feedbackSubmitted by rememberSaveable { mutableStateOf(false) }

    var ticketProblem by rememberSaveable { mutableStateOf("") }
    var draftTitle by rememberSaveable { mutableStateOf<String?>(null) }
    var draftDesc by rememberSaveable { mutableStateOf<String?>(null) }
    var draftConfirmed by rememberSaveable { mutableStateOf(false) }
    var createdMsg by rememberSaveable { mutableStateOf<String?>(null) }
    val tickets = remember { mutableStateListOf<DemoTicket>() }

    fun buildInitialAuditSeed(): List<DemoAuditEntry> {
        val e1Prev = GENESIS_HASH
        val e1Detail = "Applied 001_init.sql (tenant-scoped schema)"
        val e1Hash = auditHash(e1Prev, "acme", "system", "migrate", e1Detail)
        val e2Detail = "Signed in to tenant acme"
        val e2Hash = auditHash(e1Hash, "acme", "asha", "login", e2Detail)
        return listOf(
            DemoAuditEntry(1, "acme", "system", "migrate", e1Detail, e1Prev, e1Hash),
            DemoAuditEntry(2, "acme", "asha", "login", e2Detail, e1Hash, e2Hash)
        )
    }

    val auditLog = remember {
        mutableStateListOf<DemoAuditEntry>().apply { addAll(buildInitialAuditSeed()) }
    }

    fun appendAudit(tenantId: String, actorId: String, action: String, detail: String) {
        val prev = auditLog.lastOrNull()?.rowHash ?: GENESIS_HASH
        val hash = auditHash(prev, tenantId, actorId, action, detail)
        auditLog.add(
            DemoAuditEntry(
                seq = auditLog.size + 1,
                tenantId = tenantId,
                actorId = actorId,
                action = action,
                detail = detail,
                prevHash = prev,
                rowHash = hash
            )
        )
    }

    fun resetAuditSeed() {
        auditLog.clear()
        auditLog.addAll(buildInitialAuditSeed())
    }

    BackHandler(enabled = selectedTabIndex != 0 && !signedOut) {
        selectedTabIndex = 0
    }

    if (signedOut) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(24.dp),
            contentAlignment = Alignment.Center
        ) {
            Card(modifier = Modifier.widthIn(max = 460.dp).fillMaxWidth()) {
                Column(modifier = Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text("Signed out", style = MaterialTheme.typography.headlineSmall)
                    Text("You have signed out of PolicyDesk.", style = MaterialTheme.typography.bodyMedium)
                    Button(
                        onClick = { signedOut = false },
                        modifier = Modifier.testTag("sign_back_in_button")
                    ) {
                        Text("Sign back in")
                    }
                }
            }
        }
        return
    }

    BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
        val useRail = maxWidth >= 600.dp

        Scaffold(
            contentWindowInsets = WindowInsets.safeDrawing,
            topBar = {
                TopAppBar(
                    colors = TopAppBarDefaults.topAppBarColors(
                        containerColor = MaterialTheme.colorScheme.primary,
                        titleContentColor = MaterialTheme.colorScheme.onPrimary,
                        actionIconContentColor = MaterialTheme.colorScheme.onPrimary
                    ),
                    title = {
                        Column {
                            Text("PolicyDesk", style = MaterialTheme.typography.titleMedium)
                            Text(
                                text = "${selectedUser.email} (${selectedUser.tenantId} / ${selectedUser.role})",
                                style = MaterialTheme.typography.labelSmall
                            )
                        }
                    },
                    actions = {
                        Box {
                            TextButton(
                                onClick = { userMenuOpen = true },
                                colors = ButtonDefaults.textButtonColors(
                                    contentColor = MaterialTheme.colorScheme.onPrimary
                                ),
                                modifier = Modifier.testTag("switch_user_button")
                            ) {
                                Icon(Icons.Filled.AccountCircle, contentDescription = "Switch user")
                                Text(" ${selectedUser.name}")
                                Icon(Icons.Filled.ArrowDropDown, contentDescription = null)
                            }
                            DropdownMenu(
                                expanded = userMenuOpen,
                                onDismissRequest = { userMenuOpen = false }
                            ) {
                                DEMO_USERS.forEach { user ->
                                    DropdownMenuItem(
                                        text = { Text("${user.name} (${user.tenantId} • ${user.role})") },
                                        onClick = {
                                            userMenuOpen = false
                                            selectedUser = user
                                            answerText = null
                                            sourceLabel = null
                                            canRaiseTicket = false
                                        },
                                        modifier = Modifier.testTag("user_option_${user.id}")
                                    )
                                }
                                DropdownMenuItem(
                                    text = { Text("Sign out") },
                                    onClick = {
                                        userMenuOpen = false
                                        signedOut = true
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
                        PreviewTab.entries.forEachIndexed { index, tab ->
                            NavigationBarItem(
                                selected = selectedTabIndex == index,
                                onClick = { selectedTabIndex = index },
                                icon = { Icon(tab.icon, contentDescription = tab.label) },
                                label = { Text(tab.label) },
                                modifier = Modifier.testTag(tab.tag)
                            )
                        }
                    }
                }
            }
        ) { innerPadding ->
            Row(modifier = Modifier.fillMaxSize().padding(innerPadding)) {
                if (useRail) {
                    NavigationRail(modifier = Modifier.fillMaxHeight()) {
                        PreviewTab.entries.forEachIndexed { index, tab ->
                            NavigationRailItem(
                                selected = selectedTabIndex == index,
                                onClick = { selectedTabIndex = index },
                                icon = { Icon(tab.icon, contentDescription = tab.label) },
                                label = { Text(tab.label) },
                                modifier = Modifier.testTag("${tab.tag}_rail")
                            )
                        }
                    }
                }

                Box(
                    modifier = Modifier.fillMaxSize().padding(16.dp),
                    contentAlignment = Alignment.TopCenter
                ) {
                    when (PreviewTab.entries[selectedTabIndex]) {
                        PreviewTab.ASK -> LazyColumn(
                            modifier = Modifier.widthIn(max = 680.dp).fillMaxSize(),
                            verticalArrangement = Arrangement.spacedBy(12.dp)
                        ) {
                            item {
                                Card {
                                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                        Text("Ask about company policy", style = MaterialTheme.typography.titleMedium)
                                        OutlinedTextField(
                                            value = question,
                                            onValueChange = { question = it },
                                            label = { Text("Your question") },
                                            modifier = Modifier.fillMaxWidth().testTag("ask_question_input")
                                        )
                                        Button(
                                            onClick = {
                                                feedbackSubmitted = false
                                                val accessible = DEMO_DOCS.filter { canReadDoc(selectedUser, it) }
                                                val match = findBestSection(question, accessible)
                                                if (match != null) {
                                                    answerText = "${match.second.text} [1]"
                                                    sourceLabel = "[1] ${match.first.title}: ${match.second.title}"
                                                    canRaiseTicket = false
                                                    appendAudit(selectedUser.tenantId, selectedUser.id, "ask_answered", "Matched ${match.first.id}")
                                                } else {
                                                    val restricted = DEMO_DOCS.filter {
                                                        it.tenantId == selectedUser.tenantId && !canReadDoc(selectedUser, it)
                                                    }
                                                    val restrictedMatch = findBestSection(question, restricted)
                                                    sourceLabel = null
                                                    if (restrictedMatch != null) {
                                                        answerText = "You do not have access to that document"
                                                        canRaiseTicket = false
                                                        appendAudit(selectedUser.tenantId, selectedUser.id, "ask_denied", "Blocked ${restrictedMatch.first.id}")
                                                    } else {
                                                        answerText = "Not found in the policy documents"
                                                        canRaiseTicket = true
                                                        appendAudit(selectedUser.tenantId, selectedUser.id, "ask_not_found", question.ifBlank { "(empty)" })
                                                    }
                                                }
                                            },
                                            modifier = Modifier.testTag("ask_submit_button")
                                        ) {
                                            Text("Ask")
                                        }
                                        Text(
                                            "Access is enforced per tenant and department before documents enter search or prompts.",
                                            style = MaterialTheme.typography.bodySmall,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant
                                        )
                                    }
                                }
                            }
                            if (answerText != null) {
                                item {
                                    Card(modifier = Modifier.testTag("answer_card")) {
                                        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                            Text("Answer", style = MaterialTheme.typography.titleMedium)
                                            Text(answerText.orEmpty(), style = MaterialTheme.typography.bodyLarge)
                                            if (sourceLabel != null) {
                                                Text("Sources", style = MaterialTheme.typography.titleSmall)
                                                Text(sourceLabel.orEmpty(), style = MaterialTheme.typography.bodyMedium)
                                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                                    OutlinedButton(
                                                        onClick = { feedbackSubmitted = true },
                                                        enabled = !feedbackSubmitted,
                                                        modifier = Modifier.testTag("feedback_yes_button")
                                                    ) { Text("Useful: Yes") }
                                                    OutlinedButton(
                                                        onClick = { feedbackSubmitted = true },
                                                        enabled = !feedbackSubmitted,
                                                        modifier = Modifier.testTag("feedback_no_button")
                                                    ) { Text("No") }
                                                }
                                                if (feedbackSubmitted) {
                                                    Text("Thanks for your feedback", color = MaterialTheme.colorScheme.primary)
                                                }
                                            }
                                            if (canRaiseTicket) {
                                                OutlinedButton(
                                                    onClick = {
                                                        ticketProblem = question
                                                        selectedTabIndex = PreviewTab.HELPDESK.ordinal
                                                    },
                                                    modifier = Modifier.testTag("raise_ticket_button")
                                                ) {
                                                    Text("Raise a ticket")
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        PreviewTab.HELPDESK -> {
                            val tenantTickets = tickets.filter { it.tenantId == selectedUser.tenantId }
                            LazyColumn(
                                modifier = Modifier.widthIn(max = 680.dp).fillMaxSize(),
                                verticalArrangement = Arrangement.spacedBy(12.dp)
                            ) {
                                item {
                                    Card {
                                        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                            Text("Helpdesk", style = MaterialTheme.typography.titleMedium)
                                            OutlinedTextField(
                                                value = ticketProblem,
                                                onValueChange = { ticketProblem = it },
                                                label = { Text("Describe your problem") },
                                                minLines = 3,
                                                modifier = Modifier.fillMaxWidth().testTag("ticket_problem_input")
                                            )
                                            Button(
                                                onClick = {
                                                    val trimmed = ticketProblem.trim()
                                                    if (trimmed.isNotEmpty()) {
                                                        val shortTitle = if (trimmed.length > 50) "${trimmed.take(47)}..." else trimmed
                                                        draftTitle = "Policy inquiry: $shortTitle"
                                                        draftDesc = "Employee ${selectedUser.name} (${selectedUser.email}, ${selectedUser.department}) requested help with: \"$trimmed\""
                                                        draftConfirmed = false
                                                        createdMsg = null
                                                    }
                                                },
                                                modifier = Modifier.testTag("draft_ticket_button")
                                            ) { Text("Draft ticket") }
                                        }
                                    }
                                }
                                if (draftTitle != null) {
                                    item {
                                        Card {
                                            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                                Text("Ticket preview", style = MaterialTheme.typography.titleMedium)
                                                Text(draftTitle.orEmpty(), fontWeight = FontWeight.SemiBold)
                                                Text(draftDesc.orEmpty(), style = MaterialTheme.typography.bodySmall)
                                                Button(
                                                    onClick = {
                                                        if (!draftConfirmed) {
                                                            draftConfirmed = true
                                                            val ticketId = "TCK-%03d".format(tickets.size + 1)
                                                            tickets.add(
                                                                DemoTicket(
                                                                    id = ticketId,
                                                                    tenantId = selectedUser.tenantId,
                                                                    title = draftTitle.orEmpty(),
                                                                    description = draftDesc.orEmpty(),
                                                                    requester = selectedUser.email,
                                                                    department = selectedUser.department
                                                                )
                                                            )
                                                            createdMsg = "Ticket $ticketId created"
                                                            appendAudit(selectedUser.tenantId, selectedUser.id, "ticket_created", ticketId)
                                                        }
                                                    },
                                                    enabled = !draftConfirmed,
                                                    modifier = Modifier.testTag("confirm_ticket_button")
                                                ) { Text("Confirm") }
                                                if (createdMsg != null) {
                                                    Text(createdMsg.orEmpty(), color = MaterialTheme.colorScheme.primary)
                                                }
                                            }
                                        }
                                    }
                                }
                                item {
                                    Text(
                                        "Created tickets for ${selectedUser.tenantId} (${tenantTickets.size})",
                                        style = MaterialTheme.typography.titleSmall
                                    )
                                }
                                items(tenantTickets, key = { it.id }) { ticket ->
                                    Card {
                                        Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                            Text(
                                                "${ticket.id} • ${ticket.tenantId} • ${ticket.requester}",
                                                style = MaterialTheme.typography.labelSmall,
                                                color = MaterialTheme.colorScheme.onSurfaceVariant
                                            )
                                            Text(ticket.title, style = MaterialTheme.typography.titleSmall)
                                            Text(ticket.description, style = MaterialTheme.typography.bodySmall)
                                        }
                                    }
                                }
                            }
                        }

                        PreviewTab.MY_DATA -> {
                            val accessible = DEMO_DOCS.filter { canReadDoc(selectedUser, it) }
                            LazyColumn(
                                modifier = Modifier.widthIn(max = 680.dp).fillMaxSize(),
                                verticalArrangement = Arrangement.spacedBy(12.dp)
                            ) {
                                item {
                                    Card {
                                        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                            Text("My data", style = MaterialTheme.typography.titleMedium)
                                            Text("Tenant: ${selectedUser.tenantId}")
                                            Text("Name: ${selectedUser.name}")
                                            Text("Email: ${selectedUser.email}")
                                            Text("Department: ${selectedUser.department}")
                                            Text("Role: ${selectedUser.role}")
                                            Spacer(modifier = Modifier.height(6.dp))
                                            Text("Documents you may access", style = MaterialTheme.typography.titleSmall)
                                            accessible.forEach { doc ->
                                                Text("• ${doc.title} (${doc.tenantId} • ${doc.department})")
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        PreviewTab.AUDIT -> {
                            val filterSql = if (selectedUser.role == "admin") {
                                "SELECT id, title FROM documents d WHERE d.tenant_id = ?\nParams: [\"${selectedUser.tenantId}\"]"
                            } else {
                                val depts = listOf("General", selectedUser.department).distinct().sorted()
                                val marks = depts.joinToString(", ") { "?" }
                                val args = (listOf(selectedUser.tenantId) + depts).joinToString("\", \"", "[\"", "\"]")
                                "SELECT id, title FROM documents d WHERE d.tenant_id = ? AND d.department IN ($marks)\nParams: $args"
                            }

                            var expectedPrev = GENESIS_HASH
                            var brokenSeq: Int? = null
                            for (row in auditLog) {
                                val expectedHash = auditHash(row.prevHash, row.tenantId, row.actorId, row.action, row.detail)
                                if (row.prevHash != expectedPrev || row.rowHash != expectedHash) {
                                    brokenSeq = row.seq
                                    break
                                }
                                expectedPrev = row.rowHash
                            }

                            LazyColumn(
                                modifier = Modifier.widthIn(max = 680.dp).fillMaxSize(),
                                verticalArrangement = Arrangement.spacedBy(12.dp)
                            ) {
                                item {
                                    Card {
                                        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                            Text("Parameterized SQL Filter", style = MaterialTheme.typography.titleMedium)
                                            Surface(
                                                color = MaterialTheme.colorScheme.surfaceVariant,
                                                shape = MaterialTheme.shapes.small,
                                                modifier = Modifier.fillMaxWidth()
                                            ) {
                                                Text(
                                                    text = filterSql,
                                                    fontFamily = FontFamily.Monospace,
                                                    style = MaterialTheme.typography.bodySmall,
                                                    modifier = Modifier.padding(12.dp)
                                                )
                                            }
                                        }
                                    }
                                }
                                item {
                                    Card(
                                        colors = CardDefaults.cardColors(
                                            containerColor = if (brokenSeq == null) {
                                                MaterialTheme.colorScheme.secondaryContainer
                                            } else {
                                                MaterialTheme.colorScheme.errorContainer
                                            }
                                        )
                                    ) {
                                        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                            Row(
                                                verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                                            ) {
                                                Icon(
                                                    imageVector = if (brokenSeq == null) Icons.Filled.VerifiedUser else Icons.Filled.Warning,
                                                    contentDescription = null
                                                )
                                                Text(
                                                    text = if (brokenSeq == null) {
                                                        "Audit hash chain verified (${auditLog.size} rows intact)"
                                                    } else {
                                                        "TAMPER DETECTED at audit seq #$brokenSeq!"
                                                    },
                                                    fontWeight = FontWeight.SemiBold
                                                )
                                            }
                                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                                Button(
                                                    onClick = {
                                                        if (auditLog.isNotEmpty()) {
                                                            auditLog[0] = auditLog[0].copy(detail = "TAMPERED BY ATTACKER")
                                                        }
                                                    },
                                                    colors = ButtonDefaults.buttonColors(
                                                        containerColor = MaterialTheme.colorScheme.error
                                                    ),
                                                    modifier = Modifier.testTag("tamper_audit_button")
                                                ) { Text("Tamper row #1") }
                                                OutlinedButton(
                                                    onClick = { resetAuditSeed() },
                                                    modifier = Modifier.testTag("reset_audit_button")
                                                ) { Text("Reset demo") }
                                            }
                                        }
                                    }
                                }
                                items(auditLog, key = { it.seq }) { row ->
                                    Card {
                                        Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                            Text(
                                                "#${row.seq} • tenant=${row.tenantId} • actor=${row.actorId} • ${row.action}",
                                                style = MaterialTheme.typography.labelSmall,
                                                color = MaterialTheme.colorScheme.onSurfaceVariant
                                            )
                                            Text(row.detail, style = MaterialTheme.typography.bodyMedium)
                                            Text(
                                                "prev=${row.prevHash.take(12)}... -> hash=${row.rowHash.take(12)}...",
                                                fontFamily = FontFamily.Monospace,
                                                style = MaterialTheme.typography.labelSmall,
                                                color = MaterialTheme.colorScheme.onSurfaceVariant
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
