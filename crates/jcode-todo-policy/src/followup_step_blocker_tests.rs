#[test]
fn verified_dev_dispatch_releases_only_pdf_step_without_new_prompt() {
    let mut snapshot = snapshot(vec![
        TodoItem {
            id: "pdf".into(),
            group: Some("pdf".into()),
            stage: Some(1),
            content: "Verify full PDF cycle".into(),
            status: "pending".into(),
            step_blocker: Some(crate::TodoStepBlocker {
                reason: "Authenticated DEV dispatch was unavailable".into(),
                verification_step: "dispatch".into(),
            }),
            ..Default::default()
        },
        TodoItem {
            id: "dispatch".into(),
            group: Some("probe".into()),
            stage: Some(1),
            content: "Probe DEV dispatch".into(),
            status: "pending".into(),
            ..Default::default()
        },
    ]);
    snapshot.plan.user_intention = Some("Verify document intake on DEV".into());
    snapshot.goals.push(TodoGoal {
        group: Some("pdf".into()),
        delivery_state: Some(DeliveryState::Undelivered),
        ..Default::default()
    });
    let mut policy = FollowUpPolicy::new(true);
    let prompt = policy
        .resume_idle_plan(&snapshot)
        .follow_up
        .unwrap()
        .message;
    assert!(prompt.contains("Probe DEV dispatch"));
    assert!(!prompt.contains("Verify full PDF cycle"));
    snapshot.todos[1].status = "completed".into();
    assert!(
        policy.resume_idle_plan(&snapshot).follow_up.is_none(),
        "completion alone is not evidence"
    );
    snapshot.todos[1].details = Some("Authenticated DEV POST /dispatch returned HTTP 204".into());
    snapshot.todos[1].completion_confidence = Some(ConfidenceState::Verified);
    let prompt = policy
        .resume_idle_plan(&snapshot)
        .follow_up
        .unwrap()
        .message;
    assert!(prompt.contains("Verify full PDF cycle"));
    assert_eq!(
        snapshot.goals[0].delivery_state,
        Some(DeliveryState::Undelivered)
    );
    assert!(is_incomplete_todo(&snapshot.todos[0]));
    snapshot.todos[1].status = "pending".into();
    assert!(unresolved_step_blocker(&snapshot.todos[0], &snapshot.todos).is_some());
}

#[test]
fn incomplete_budget_accepts_legacy_todo_item_fingerprint() {
    let legacy = r#"{"fingerprint":[{"content":"x","status":"pending","priority":"high","id":"a"}],"attempts":2}"#;
    let budget: IncompleteTodoBudget = serde_json::from_str(legacy).expect("legacy budget");
    assert_eq!(budget.attempts_used(), 2);
}
