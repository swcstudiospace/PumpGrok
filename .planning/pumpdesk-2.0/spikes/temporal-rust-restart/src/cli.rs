//! Minimal `--flag value` parsing, to keep the dependency list short.

use std::collections::BTreeMap;

/// Parsed command line: a subcommand and `--key value` flags.
#[derive(Debug, Default, PartialEq, Eq)]
pub struct Args {
    /// First positional argument, if any.
    pub command: Option<String>,
    flags: BTreeMap<String, String>,
}

impl Args {
    /// Parses `[command] [--key value]...`.
    pub fn parse<I: IntoIterator<Item = String>>(args: I) -> Result<Self, String> {
        let mut it = args.into_iter();
        let mut out = Args::default();
        while let Some(a) = it.next() {
            if let Some(key) = a.strip_prefix("--") {
                let v = it
                    .next()
                    .ok_or_else(|| format!("flag --{key} needs a value"))?;
                out.flags.insert(key.to_owned(), v);
            } else if out.command.is_none() {
                out.command = Some(a);
            } else {
                return Err(format!("unexpected argument {a:?}"));
            }
        }
        Ok(out)
    }

    /// String flag with a default.
    pub fn str_or(&self, key: &str, default: &str) -> String {
        self.flags
            .get(key)
            .cloned()
            .unwrap_or_else(|| default.to_owned())
    }

    /// Required string flag.
    pub fn required(&self, key: &str) -> Result<String, String> {
        self.flags
            .get(key)
            .cloned()
            .ok_or_else(|| format!("missing --{key}"))
    }

    /// Numeric flag with a default.
    pub fn num_or<T: std::str::FromStr>(&self, key: &str, default: T) -> Result<T, String> {
        match self.flags.get(key) {
            None => Ok(default),
            Some(v) => v
                .parse()
                .map_err(|_| format!("--{key}: {v:?} is not a valid number")),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn p(s: &str) -> Result<Args, String> {
        Args::parse(s.split_whitespace().map(str::to_owned))
    }

    #[test]
    fn parses_command_and_flags() {
        let a = p("start --steps 7 --workflow-id x").unwrap();
        assert_eq!(a.command.as_deref(), Some("start"));
        assert_eq!(a.num_or("steps", 5u32).unwrap(), 7);
        assert_eq!(a.str_or("workflow-id", "d"), "x");
        assert_eq!(a.num_or("timer-ms", 9u64).unwrap(), 9);
        assert!(a.required("nope").is_err());
    }

    #[test]
    fn rejects_bad_input() {
        assert!(p("start --steps").is_err());
        assert!(p("start extra").is_err());
        assert!(p("start --steps x").unwrap().num_or("steps", 1u32).is_err());
    }
}
