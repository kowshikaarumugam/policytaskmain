const {
  initializeTestEnvironment,
  assertFails,
  assertSucceeds,
} = require("@firebase/rules-unit-testing");
const { test, before, after, beforeEach } = require("node:test");
const fs = require("node:fs");

let testEnv;
const PROJECT_ID = process.env.GCP_PROJECT || "demo-no-project";
const ALICE_UID = "alice_policy_owner";
const BOB_UID = "bob_other_user";

const [emulatorHost, emulatorPortStr] = (
  process.env.FIRESTORE_EMULATOR_HOST || "127.0.0.1:8085"
).split(":");
const emulatorPort = parseInt(emulatorPortStr, 10);

before(async () => {
  const rules = fs.readFileSync("./firestore.rules", "utf8");
  testEnv = await initializeTestEnvironment({
    projectId: PROJECT_ID,
    firestore: {
      rules,
      host: emulatorHost,
      port: emulatorPort,
    },
  });
});

after(async () => {
  if (testEnv) {
    await testEnv.cleanup();
  }
});

beforeEach(async () => {
  if (testEnv) {
    await testEnv.clearFirestore();
  }
});

test("Unauthenticated user cannot read or write any PolicyDesk collections", async () => {
  const unauthDb = testEnv.unauthenticatedContext().firestore();
  await assertFails(unauthDb.collection("users").doc(ALICE_UID).collection("policies").get());
  await assertFails(
    unauthDb
      .collection("users")
      .doc(ALICE_UID)
      .collection("policies")
      .doc("pol_1")
      .set({
        userId: ALICE_UID,
        title: "Security Policy",
        category: "SECURITY",
        version: "v1.0",
        content: "All credentials must rotate every 90 days.",
        createdAt: new Date(Date.now() - 1000),
        updatedAt: new Date(Date.now() - 1000),
      })
  );
});

test("Cross-user isolation: Bob cannot read or modify Alice's policies, tickets, or logs", async () => {
  const ts = new Date(Date.now() - 5000);
  await testEnv.withSecurityRulesDisabled(async (context) => {
    const db = context.firestore();
    await db.collection("users").doc(ALICE_UID).collection("policies").doc("pol_1").set({
      userId: ALICE_UID,
      title: "PII Handling Policy",
      category: "COMPLIANCE",
      version: "v1.0",
      content: "Never share customer PII outside encrypted channels.",
      createdAt: ts,
      updatedAt: ts,
    });
    await db.collection("users").doc(ALICE_UID).collection("tickets").doc("tkt_1").set({
      userId: ALICE_UID,
      subject: "Need access to billing logs",
      requester: "sam@acme.io",
      description: "Requesting temporary read access to production billing logs.",
      category: "ACCESS",
      priority: "HIGH",
      status: "OPEN",
      requiresApproval: false,
      createdAt: ts,
      updatedAt: ts,
    });
  });

  const bobDb = testEnv.authenticatedContext(BOB_UID).firestore();
  await assertFails(bobDb.collection("users").doc(ALICE_UID).collection("policies").get());
  await assertFails(bobDb.collection("users").doc(ALICE_UID).collection("policies").doc("pol_1").get());
  await assertFails(
    bobDb.collection("users").doc(ALICE_UID).collection("tickets").doc("tkt_1").update({
      status: "RESOLVED",
      updatedAt: new Date(Date.now() - 1000),
    })
  );
});

test("Policies: valid create, partial update, reject ghost @DocumentId 'id' and future timestamps", async () => {
  const aliceDb = testEnv.authenticatedContext(ALICE_UID).firestore();
  const created = new Date(Date.now() - 10000);

  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).collection("policies").doc("pol_1").set({
      userId: ALICE_UID,
      title: "Expense & Travel Policy",
      category: "HR",
      version: "v2.1",
      content: "Meals up to $75/day are reimbursable with itemized receipts.",
      createdAt: created,
      updatedAt: created,
    })
  );

  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).collection("policies").doc("pol_1").update({
      version: "v2.2",
      updatedAt: new Date(Date.now() - 1000),
    })
  );

  // Reject ghost 'id' field
  await assertFails(
    aliceDb.collection("users").doc(ALICE_UID).collection("policies").doc("pol_2").set({
      id: "pol_2",
      userId: ALICE_UID,
      title: "Ghost ID Policy",
      category: "GENERAL",
      version: "v1.0",
      content: "This payload includes an unexpected id key.",
      createdAt: created,
      updatedAt: created,
    })
  );

  // Reject tampered future timestamp
  await assertFails(
    aliceDb.collection("users").doc(ALICE_UID).collection("policies").doc("pol_3").set({
      userId: ALICE_UID,
      title: "Future Policy",
      category: "GENERAL",
      version: "v1.0",
      content: "Timestamp is in the future.",
      createdAt: new Date(Date.now() + 60000),
      updatedAt: created,
    })
  );
});

test("Tickets & Pending Actions: parent existence check, AI triage update, and terminal state locks", async () => {
  const aliceDb = testEnv.authenticatedContext(ALICE_UID).firestore();
  const created = new Date(Date.now() - 10000);

  // Create ticket
  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).collection("tickets").doc("tkt_1").set({
      userId: ALICE_UID,
      subject: "Refund override for annual plan",
      requester: "finance@acme.io",
      description: "Customer requests full refund 45 days after renewal.",
      category: "BILLING",
      priority: "MEDIUM",
      status: "OPEN",
      requiresApproval: false,
      createdAt: created,
      updatedAt: created,
    })
  );

  // AI triage update
  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).collection("tickets").doc("tkt_1").update({
      priority: "HIGH",
      status: "AWAITING_APPROVAL",
      requiresApproval: true,
      aiSummary: "Exceeds standard 30-day refund window; requires finance lead sign-off.",
      suggestedReply: "We have escalated your refund request for manager review.",
      updatedAt: new Date(Date.now() - 2000),
    })
  );

  // Pending action referencing non-existent ticket must fail
  await assertFails(
    aliceDb.collection("users").doc(ALICE_UID).collection("pending_actions").doc("act_bad").set({
      userId: ALICE_UID,
      ticketId: "missing_ticket",
      ticketSubject: "Ghost",
      actionTitle: "Approve orphan refund",
      rationale: "No parent ticket exists.",
      riskLevel: "HIGH",
      status: "PENDING",
      createdAt: created,
      updatedAt: created,
    })
  );

  // Pending action referencing valid ticket succeeds
  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).collection("pending_actions").doc("act_1").set({
      userId: ALICE_UID,
      ticketId: "tkt_1",
      ticketSubject: "Refund override for annual plan",
      actionTitle: "Approve 45-day exception refund ($1,200)",
      rationale: "Requires VP/Finance sign-off per Billing Policy section 4.2.",
      riskLevel: "HIGH",
      status: "PENDING",
      createdAt: created,
      updatedAt: created,
    })
  );

  // Approve pending action
  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).collection("pending_actions").doc("act_1").update({
      status: "APPROVED",
      reviewerNote: "Approved as one-time goodwill exception.",
      updatedAt: new Date(Date.now() - 1000),
    })
  );

  // Terminal state lock: cannot modify approved pending action again
  await assertFails(
    aliceDb.collection("users").doc(ALICE_UID).collection("pending_actions").doc("act_1").update({
      status: "REJECTED",
      updatedAt: new Date(Date.now() - 500),
    })
  );

  // Resolve ticket
  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).collection("tickets").doc("tkt_1").update({
      status: "RESOLVED",
      updatedAt: new Date(Date.now() - 500),
    })
  );

  // Terminal state lock: resolved ticket cannot be updated
  await assertFails(
    aliceDb.collection("users").doc(ALICE_UID).collection("tickets").doc("tkt_1").update({
      priority: "LOW",
      updatedAt: new Date(Date.now() - 200),
    })
  );
});

test("Interactions, Evals, and Append-only Audit Logs", async () => {
  const aliceDb = testEnv.authenticatedContext(ALICE_UID).firestore();
  const created = new Date(Date.now() - 10000);

  // Interaction create + feedback update
  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).collection("interactions").doc("int_1").set({
      userId: ALICE_UID,
      question: "What is the meal expense limit?",
      answer: "Up to $75/day per Expense & Travel Policy.",
      citedPolicyTitles: ["Expense & Travel Policy"],
      feedbackRating: "NONE",
      createdAt: created,
      updatedAt: created,
    })
  );
  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).collection("interactions").doc("int_1").update({
      feedbackRating: "HELPFUL",
      updatedAt: new Date(Date.now() - 1000),
    })
  );

  // Golden Eval create + run update
  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).collection("evals").doc("eval_1").set({
      userId: ALICE_UID,
      question: "Can employees expense alcohol without receipts?",
      expectedTopic: "Itemized receipt requirement",
      lastScore: 0,
      evalStatus: "NOT_RUN",
      createdAt: created,
      updatedAt: created,
    })
  );
  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).collection("evals").doc("eval_1").update({
      lastAnswer: "No, itemized receipts are required for all meal/beverage claims.",
      lastScore: 95,
      evalStatus: "PASSED",
      rationale: "Accurately cited receipt policy.",
      updatedAt: new Date(Date.now() - 1000),
    })
  );

  // Audit Log append-only
  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).collection("audit_logs").doc("log_1").set({
      userId: ALICE_UID,
      actorEmail: "alice@acme.io",
      eventType: "ACTION_APPROVED",
      targetTitle: "Approve 45-day exception refund",
      details: "Approved by workspace owner.",
      createdAt: created,
    })
  );
  await assertFails(
    aliceDb.collection("users").doc(ALICE_UID).collection("audit_logs").doc("log_1").update({
      details: "Tampered log",
    })
  );
  await assertFails(
    aliceDb.collection("users").doc(ALICE_UID).collection("audit_logs").doc("log_1").delete()
  );
});
