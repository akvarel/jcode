use super::{Agent, Arc, Mutex, subscribe_working_dir_replacement};

fn log_ignored_subscribe_working_dir(session_id: &str, current: &str, reported: &str) {
    crate::logging::warn(&format!(
        "Ignoring subscribe working_dir {} for session {}: it is the home directory while the session is already bound to {} (issue #481)",
        reported, session_id, current
    ));
}

pub(super) fn apply_or_defer_subscribe_working_dir(
    agent: &Arc<Mutex<Agent>>,
    working_dir: &str,
    session_id: &str,
) {
    let home = jcode_env::home_dir();
    if let Ok(mut agent_guard) = agent.try_lock() {
        match subscribe_working_dir_replacement(
            agent_guard.working_dir(),
            working_dir,
            home.as_deref(),
        ) {
            Some(accepted) => agent_guard.set_working_dir(&accepted),
            None => {
                if let Some(current) = agent_guard.working_dir()
                    && current != working_dir
                {
                    log_ignored_subscribe_working_dir(session_id, current, working_dir);
                }
            }
        }
        return;
    }

    let agent = Arc::clone(agent);
    let working_dir = working_dir.to_string();
    let session_id = session_id.to_string();
    crate::runtime_activity::spawn(async move {
        let mut agent_guard = agent.lock().await;
        match subscribe_working_dir_replacement(
            agent_guard.working_dir(),
            &working_dir,
            home.as_deref(),
        ) {
            Some(accepted) => {
                agent_guard.set_working_dir(&accepted);
                crate::logging::info(&format!(
                    "Applied deferred subscribe working directory for session {}",
                    session_id
                ));
            }
            None => {
                if let Some(current) = agent_guard.working_dir()
                    && current != working_dir
                {
                    log_ignored_subscribe_working_dir(&session_id, current, &working_dir);
                }
            }
        }
    });
}

pub(super) fn apply_or_defer_subscribe_selfdev(agent: &Arc<Mutex<Agent>>, session_id: &str) {
    if let Ok(mut agent_guard) = agent.try_lock() {
        if !agent_guard.is_canary() {
            agent_guard.set_canary("self-dev");
        }
        return;
    }

    let agent = Arc::clone(agent);
    let session_id = session_id.to_string();
    crate::runtime_activity::spawn(async move {
        let mut agent_guard = agent.lock().await;
        if !agent_guard.is_canary() {
            agent_guard.set_canary("self-dev");
        }
        crate::logging::info(&format!(
            "Applied deferred self-dev subscribe metadata for session {}",
            session_id
        ));
    });
}
