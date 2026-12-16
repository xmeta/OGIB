use std::process::Command;

#[test]
fn exit_codes_and_invalid_arguments() {
    for (args, expected) in [
        (vec!["demo", "42"], 0),
        (vec!["demo", "42", "0"], 1),
        (vec![], 2),
        (vec!["demo"], 2),
        (vec!["bad", "42"], 2),
        (vec!["demo", "-1"], 2),
        (vec!["demo", "18446744073709551616"], 2),
        (vec!["demo", "42", "bad"], 2),
        (vec!["demo", "42", "4294967296"], 2),
        (vec!["demo", "42", "1", "extra"], 2),
    ] {
        let output = Command::new(env!("CARGO_BIN_EXE_ogib")).args(&args).output().unwrap();
        assert_eq!(output.status.code(), Some(expected), "args={args:?}, stderr={:?}", output.stderr);
        if expected == 2 { assert!(!output.stderr.is_empty()); }
    }
}
