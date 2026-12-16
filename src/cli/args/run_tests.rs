use super::*;

#[test]
fn run_json_subcommand_parses() {
    on_cli_parser_stack(check_run_json_subcommand);
}

fn check_run_json_subcommand() {
    let args =
        Args::try_parse_from(["jcode", "run", "--json", "--effort", "high", "hello"]).unwrap();
    match args.command {
        Some(Command::Run {
            json,
            ndjson,
            message,
            effort,
            video,
            plan_ref,
        }) => {
            assert_eq!(effort.as_deref(), Some("high"));
            assert!(video.is_empty());
            assert!(plan_ref.is_none());
            assert!(json);
            assert!(!ndjson);
            assert_eq!(message, "hello");
        }
        other => panic!("unexpected command: {:?}", other),
    }
}

#[test]
fn run_video_paths_are_repeatable_with_serverless() {
    on_cli_parser_stack(|| {
        let args = Args::try_parse_from([
            "jcode",
            "run",
            "--serverless",
            "--plan-ref",
            "session_root/lane-video",
            "--video",
            "before demo.mp4",
            "--video",
            "after.webm",
            "Compare the recordings",
        ])
        .unwrap();
        assert!(args.serverless);
        let Some(Command::Run {
            message,
            video,
            plan_ref,
            ..
        }) = args.command
        else {
            panic!("expected run");
        };
        assert_eq!(message, "Compare the recordings");
        assert_eq!(plan_ref.as_deref(), Some("session_root/lane-video"));
        assert_eq!(
            video,
            [
                std::path::Path::new("before demo.mp4"),
                std::path::Path::new("after.webm")
            ]
        );
    });
}

#[test]
fn run_ndjson_subcommand_parses() {
    on_cli_parser_stack(check_run_ndjson_subcommand);
}

fn check_run_ndjson_subcommand() {
    let args = Args::try_parse_from(["jcode", "run", "--ndjson", "hello"]).unwrap();
    match args.command {
        Some(Command::Run {
            json,
            ndjson,
            message,
            effort,
            video,
            plan_ref,
        }) => {
            assert_eq!(effort, None);
            assert!(video.is_empty());
            assert!(plan_ref.is_none());
            assert!(!json);
            assert!(ndjson);
            assert_eq!(message, "hello");
        }
        other => panic!("unexpected command: {:?}", other),
    }
}
