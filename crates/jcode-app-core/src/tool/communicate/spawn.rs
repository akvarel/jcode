use super::{CommunicateInput, REQUEST_ID, ensure_success, send_request};
use super::{Request, Result, ServerEvent, ToolContext, ToolOutput};
use jcode_swarm_core::derive_swarm_task_label;

pub(super) async fn execute(params: &CommunicateInput, ctx: &ToolContext) -> Result<ToolOutput> {
    let label = params.required_spawn_label()?;
    // A linked worker owns one lane in the coordinator's todo
    // list: the lane named `label` in `phase` (default: the active
    // phase). When it does not exist it is created with one todo
    // named after the label, with the prompt as its details. The
    // worker's own todo list is that lane and syncs only it.
    let prompt = params.spawn_initial_message();
    let (lane_id, seeded_count) = if params.standalone {
        anyhow::ensure!(
            params.phase.is_none() && params.tasks.is_none(),
            "Standalone spawn cannot select a plan phase or seed lane tasks"
        );
        anyhow::ensure!(prompt.is_some(), "Standalone spawn requires a prompt");
        (None, 0)
    } else {
        let (lane_id, seeded_count) = prepare_spawn_lane(
            &ctx.session_id,
            &label,
            params.phase,
            prompt.as_deref(),
            params.tasks.as_deref().map_or(&[], |tasks| tasks),
        )?;
        (Some(lane_id), seeded_count)
    };
    let request = Request::CommSpawn {
        id: REQUEST_ID,
        session_id: ctx.session_id.clone(),
        working_dir: params.working_dir.clone(),
        initial_message: prompt,
        request_nonce: None,
        spawn_mode: params.spawn_mode.clone(),
        model: params.model.clone(),
        // Worker effort is not agent-controlled: the server applies
        // `agents.swarm_effort` (default "low").
        effort: None,
        label: Some(label),
        lane_id: lane_id.clone(),
    };

    match send_request(request).await {
        Ok(ServerEvent::CommSpawnResponse { new_session_id, .. }) if !new_session_id.is_empty() => {
            if let Some(lane_id) = lane_id {
                let plan_ref = crate::todo::handoff::reference(&ctx.session_id, &lane_id);
                Ok(ToolOutput::new(format!(
                    "Spawned new agent: {new_session_id}\nLane {lane_id}: {seeded_count} todo item(s) prepopulated before startup and synced to your lane. Coordinator plan reference: {plan_ref}"
                )).with_metadata(serde_json::json!({"session_id": new_session_id, "lane": lane_id, "plan_ref": plan_ref, "seeded_todo_count": seeded_count, "lane_synced": true})))
            } else {
                Ok(
                    ToolOutput::new(format!("Spawned standalone agent: {new_session_id}"))
                        .with_metadata(
                            serde_json::json!({"session_id": new_session_id, "lane_synced": false}),
                        ),
                )
            }
        }
        Ok(response) => {
            ensure_success(&response)?;
            Err(anyhow::anyhow!(
                "Spawn succeeded but new session ID was not returned."
            ))
        }
        Err(e) => Err(anyhow::anyhow!("Failed to spawn agent: {}", e)),
    }
}

pub(super) fn prepare_spawn_lane(
    session_id: &str,
    label: &str,
    phase: Option<u32>,
    prompt: Option<&str>,
    tasks: &[String],
) -> Result<(String, usize)> {
    let write = crate::todo::TodoWrite::lock(session_id)?;
    let todos = write.load()?;
    let title = derive_swarm_task_label(label).unwrap_or_else(|| label.to_owned());
    let mut n = todos.len() + 1;
    while todos.iter().any(|t| t.id == format!("lane-{n}")) {
        n += 1;
    }
    let (updated, lane_id) = crate::todo::stages::ensure_spawn_lane_with_tasks(
        &todos,
        label,
        phase,
        &title,
        prompt,
        &format!("lane-{n}"),
        tasks,
    );
    if updated != todos {
        write.save_lane(&updated, &lane_id)?;
    }
    let count = crate::todo::stages::lane_todos_for_worker(&updated, &lane_id).len();
    Ok((lane_id, count))
}
