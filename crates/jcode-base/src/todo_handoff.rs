//! Read-only references to a coordinator's persisted todo plan.
use super::TodoItem;
use anyhow::{Context, Result, bail, ensure};

pub fn reference(session: &str, selector: &str) -> String {
    format!("{session}/{selector}")
}

fn parse(reference: &str) -> Result<(&str, &str)> {
    let (session, selector) = reference
        .split_once('/')
        .context("Expected SESSION/STEP or SESSION/LANE")?;
    ensure!(
        super::store::is_safe_session_id(session),
        "Invalid plan session ID"
    );
    ensure!(
        !selector.trim().is_empty()
            && selector.len() <= 1024
            && !selector.chars().any(char::is_control),
        "Invalid plan step or lane reference"
    );
    Ok((session, selector))
}

fn select<'a>(todos: &'a [TodoItem], selector: &str) -> Result<Vec<&'a TodoItem>> {
    if selector.starts_with(super::stages::LANE_ID_PREFIX) {
        let lane: Vec<_> = todos
            .iter()
            .filter(|todo| super::stages::lane_id(todo) == selector)
            .collect();
        ensure!(!lane.is_empty(), "Referenced plan lane was not found");
        return Ok(lane);
    }
    if let Some(step) = todos.iter().find(|todo| todo.id == selector) {
        return Ok(vec![step]);
    }
    let mut steps = todos.iter().filter(|todo| todo.content == selector);
    let Some(step) = steps.next() else {
        bail!("Referenced plan step was not found")
    };
    ensure!(
        steps.next().is_none(),
        "Plan step name is ambiguous; use its ID"
    );
    Ok(vec![step])
}

/// Resolve an explicit local reference without importing or modifying the plan.
pub fn context(reference: &str, resume_session: Option<&str>) -> Result<String> {
    let (session, selector) = parse(reference)?;
    ensure!(
        resume_session != Some(session),
        "Run the delegated task in a separate session, not the coordinator's session"
    );
    let todos = super::load_todos(session)?;
    let steps = select(&todos, selector)?;
    let goals = super::load_goals(session)?;
    fn group(label: Option<&str>) -> Option<&str> {
        label.map(str::trim).filter(|label| !label.is_empty())
    }
    let selected: Vec<_> = steps
        .iter()
        .map(|todo| {
            let acceptance = goals
                .iter()
                .find(|goal| group(goal.group.as_deref()) == group(todo.group.as_deref()))
                .and_then(|goal| goal.feedback_loop.as_deref());
            serde_json::json!({
                "id": todo.id, "step": todo.content, "status": todo.status,
                "details": todo.details, "acceptance": acceptance,
            })
        })
        .collect();
    Ok(format!(
        "Coordinator plan context (read-only snapshot). Work only on the assigned scope. Do not copy, replace, or edit the coordinator's plan. Return your result and verification evidence to the coordinator.\n{}",
        serde_json::json!({"plan_ref":reference,"steps":selected})
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_scoped_refs_and_rejects_path_traversal() {
        assert_eq!(
            parse("session_1/lane:2:ui").unwrap(),
            ("session_1", "lane:2:ui")
        );
        for input in [
            "../todo",
            "/etc/passwd",
            "session/",
            "session",
            "session/a\nb",
        ] {
            assert!(parse(input).is_err(), "{input:?}");
        }
        assert!(context("session/step", Some("session")).is_err());
    }

    #[test]
    fn exact_id_wins_and_lane_order_is_preserved_without_neighbors() {
        let task = |id: &str, name: &str, group: &str| TodoItem {
            id: id.into(),
            content: name.into(),
            group: Some(group.into()),
            stage: Some(1),
            ..Default::default()
        };
        let todos = [
            task("1", "Same name", "ui"),
            task("2", "Same name", "api"),
            task("3", "Verify", "ui"),
        ];
        assert!(select(&todos, "Same name").is_err());
        assert_eq!(select(&todos, "2").unwrap(), [&todos[1]]);
        assert_eq!(select(&todos, "lane:1:ui").unwrap(), [&todos[0], &todos[2]]);
        assert!(select(&todos, "missing").is_err());
    }
}
