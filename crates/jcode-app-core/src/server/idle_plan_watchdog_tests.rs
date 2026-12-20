use super::*;
use crate::message::ContentBlock;

#[tokio::test]
async fn idle_plan_watchdog_resumes_answered_session_without_user_prompt() {
    let _env_lock = crate::storage::lock_test_env();
    let temp = tempfile::tempdir().unwrap();
    let _home = ScopedEnvVar::set("JCODE_HOME", temp.path().to_str().unwrap());
    let _wake_mode = ScopedEnvVar::set("JCODE_WAKE_MODE", "internal");
    let provider = Arc::new(StreamingMockProvider::default());
    for index in 0..=3 {
        // A recovery campaign can reach the policy's diagnostic turn only
        // when its earlier continuations attempt work rather than just talk.
        let tool_use_id = format!("watchdog-read-{index}");
        provider.queue_response(vec![
            StreamEvent::ToolUseStart {
                id: tool_use_id.clone(),
                name: "read".into(),
            },
            StreamEvent::ToolInputDelta("{}".into()),
            StreamEvent::ToolUseEnd,
            StreamEvent::ToolResult {
                tool_use_id,
                content: "The plan remains unchanged.".into(),
                is_error: false,
            },
            StreamEvent::TextDelta(
                if index == 3 {
                    "Alternative attempted."
                } else {
                    "Saved plan picked up."
                }
                .to_string(),
            ),
            StreamEvent::MessageEnd { stop_reason: None },
        ]);
    }
    let agent = test_agent(provider).await;
    let session_id = {
        let mut guard = agent.lock().await;
        guard.add_message(
            Role::Assistant,
            vec![ContentBlock::Text {
                text: "I saved the plan.".to_string(),
                cache_control: None,
            }],
        );
        guard.session_id().to_string()
    };
    crate::todo::save_plan(
        &session_id,
        &crate::todo::TodoPlan {
            user_intention: Some("Finish the assignment".into()),
            ..Default::default()
        },
    )
    .unwrap();
    crate::todo::save_todos(
        &session_id,
        &[crate::todo::TodoItem {
            id: "step".into(),
            content: "Finish next step".into(),
            status: "pending".into(),
            ..Default::default()
        }],
    )
    .unwrap();
    super::super::runtime_ssh_loops::initialize_remote_session(&session_id, true).unwrap();
    let sessions = Arc::new(super::super::session_manager::SessionManager::from_agents(
        HashMap::from([(session_id.clone(), agent.clone())]),
    ));
    let (tx, mut rx) = mpsc::unbounded_channel();
    let members = Arc::new(RwLock::new(HashMap::from([(
        session_id.clone(),
        attached_swarm_member(&session_id, tx),
    )])));
    let (swarms, history, counter, events) = empty_swarm_status_state();
    let context = super::super::live_turn::LiveTurnSwarmContext::new(
        &members, &swarms, &history, &counter, &events,
    );
    super::super::orchestration_watchdog::reconcile_idle_plans(&sessions, &context).await;
    timeout(Duration::from_secs(5), async {
        while let Some(event) = rx.recv().await.map(unwrap_test_turn_event) {
            if matches!(event, ServerEvent::TextDelta { text } if text.contains("Alternative attempted.")) {
                return;
            }
        }
        panic!("session closed before its saved plan resumed");
    }).await.expect("watchdog should escalate to a recovery turn without a user prompt");
    let _finished = agent.lock().await;
}
