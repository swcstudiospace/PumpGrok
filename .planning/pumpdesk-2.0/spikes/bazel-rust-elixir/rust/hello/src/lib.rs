//! Hello-world Rust library for the PumpDesk 2.0 Bazel spike (issue #270).

/// Returns a greeting for `name`.
pub fn greet(name: &str) -> String {
    format!("Hello, {name}, from Rust!")
}

#[cfg(test)]
mod tests {
    use super::greet;

    #[test]
    fn greets_by_name() {
        assert_eq!(greet("PumpDesk"), "Hello, PumpDesk, from Rust!");
    }
}
