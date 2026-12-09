//! Reconcile saved coordinator plans that have no active turn to drive them.
use super::super::{
    SessionAgents, fanout_session_event,
    live_turn::{LiveTurnSwarmContext, spawn_tracked_live_turn},
    runtime_ssh_loops::idle_plan_followup,
};
use crate::protocol::{NotificationType, ServerEvent};

pub(in crate::server) async fn reconcile(sessions: &SessionAgents, swarm: &LiveTurnSwarmContext) {
    if crate::config::config().server.wake_mode == crate::config::WakeMode::External {
        return;
    }
    let candidates: Vec<_> = swarm
        .members
        .read()
        .await
        .values()
        .filter(|member| {
            !member.is_headless
                && member.report_back_to_session_id.is_none()
                && (!member.event_txs.is_empty() || !member.event_tx.is_closed())
        })
        .map(|member| member.session_id.clone())
        .collect();
    for id in candidates {
        let Some(agent) = sessions.read().await.get(&id).cloned() else {
            continue;
        };
        let Ok(agent) = agent.try_lock_owned() else {
            continue;
        };
        if agent.visible_conversation_message_count() == 0 || agent.session_lease_blocked() {
            continue;
        }
        let Ok(_admission) = crate::runtime_activity::global().try_enter_session(&id) else {
            continue;
        };
        let decision = match idle_plan_followup(&id) {
            Ok(decision) => decision,
            Err(error) => {
                crate::logging::warn(&format!("Cannot reconcile saved plan for {id}: {error}"));
                continue;
            }
        };
        if let Some(followup) = decision.follow_up {
            let notice = followup.notice;
            if spawn_tracked_live_turn(
                &id,
                agent,
                followup.message,
                None,
                None,
                Some(notice.clone()),
                swarm.clone(),
            )
            .await
            {
                notify(swarm, &id, notice).await;
            }
        } else if let Some(notice) = decision.notice {
            drop(agent);
            notify(swarm, &id, notice).await;
        }
    }
}

async fn notify(swarm: &LiveTurnSwarmContext, id: &str, message: String) {
    fanout_session_event(
        &swarm.members,
        id,
        ServerEvent::Notification {
            from_session: "runtime".into(),
            from_name: Some("daemon continuation".into()),
            notification_type: NotificationType::Message {
                scope: Some("runtime".into()),
                channel: None,
                tldr: None,
            },
            message,
        },
    )
    .await;
}
