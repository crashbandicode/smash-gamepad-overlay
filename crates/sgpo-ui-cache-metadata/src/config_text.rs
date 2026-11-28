//! Reading the two string fields of `config.json` without the heap.
//!
//! The plugin reads its config again at every match start, inside a game hook, so the text is parsed in place
//! and a value is unescaped into a buffer the caller owns.

/// The string value of the first `"field"` key in `contents`, unescaped into `out`.
///
/// `None` when the key is absent, its value is not a string, an escape is not one of `\" \\ \/ \n \r \t`, the
/// string is not closed, or the value does not fit in `out`.
pub fn json_string_field<'a>(contents: &str, field: &str, out: &'a mut [u8]) -> Option<&'a str> {
    let after_key = &contents[key_end(contents, field)?..];
    let colon = after_key.find(':')?;
    let value = after_key[colon + 1..].trim_start();
    let mut chars = value.strip_prefix('"')?.chars();
    let mut len = 0;
    loop {
        let ch = match chars.next()? {
            '"' => break,
            '\\' => match chars.next()? {
                escaped @ ('"' | '\\' | '/') => escaped,
                'n' => '\n',
                'r' => '\r',
                't' => '\t',
                _ => return None,
            },
            ch => ch,
        };
        let end = len + ch.len_utf8();
        ch.encode_utf8(out.get_mut(len..end)?);
        len = end;
    }
    core::str::from_utf8(&out[..len]).ok()
}

/// The index just past the closing quote of the first `"field"` in `contents`.
fn key_end(contents: &str, field: &str) -> Option<usize> {
    let bytes = contents.as_bytes();
    let key = field.as_bytes();
    (0..bytes.len()).find_map(|at| {
        let rest = bytes[at..].strip_prefix(b"\"")?.strip_prefix(key)?;
        (rest.first() == Some(&b'"')).then_some(at + key.len() + 2)
    })
}

/// The longest prefix of `bytes` that is valid UTF-8 (a file cut in the middle of a character still parses).
pub fn utf8_prefix(bytes: &[u8]) -> &str {
    match core::str::from_utf8(bytes) {
        Ok(text) => text,
        Err(error) => core::str::from_utf8(&bytes[..error.valid_up_to()]).unwrap_or(""),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn field<'a>(contents: &str, name: &str, out: &'a mut [u8]) -> Option<&'a str> {
        json_string_field(contents, name, out)
    }

    #[test]
    fn reads_the_fields_of_the_shipped_config() {
        let config = "{\n  \"active_skin\": \"auto\",\n  \"switch\": \"switch_pro_alt_builtin\",\n  \"gamecube\" : \"gamecube_tron_builtin\"\n}\n";
        let mut out = [0u8; 64];
        assert_eq!(field(config, "active_skin", &mut out), Some("auto"));
        assert_eq!(field(config, "switch", &mut out), Some("switch_pro_alt_builtin"));
        assert_eq!(field(config, "gamecube", &mut out), Some("gamecube_tron_builtin"));
        assert_eq!(field(config, "missing", &mut out), None);
    }

    #[test]
    fn a_key_is_matched_whole_and_the_first_one_wins() {
        let config = r#"{"my_active_skin": "x", "active_skin": "first", "active_skin": "second"}"#;
        let mut out = [0u8; 16];
        assert_eq!(field(config, "active_skin", &mut out), Some("first"));
        assert_eq!(field(config, "active", &mut out), None, "a longer key is not this key");
    }

    #[test]
    fn unescapes_and_keeps_other_characters() {
        let mut out = [0u8; 32];
        assert_eq!(field(r#"{"k": "a\"b\\c\/d\n\r\té"}"#, "k", &mut out), Some("a\"b\\c/d\n\r\té"));
    }

    #[test]
    fn refuses_what_is_not_a_closed_string_that_fits() {
        let mut out = [0u8; 4];
        assert_eq!(field(r#"{"k": 12}"#, "k", &mut out), None, "a number");
        assert_eq!(field(r#"{"k" "v"}"#, "k", &mut out), None, "no colon");
        assert_eq!(field(r#"{"k": "abc"#, "k", &mut out), None, "not closed");
        assert_eq!(field(r#"{"k": "a\u0041"}"#, "k", &mut out), None, "an escape this reader does not know");
        assert_eq!(field(r#"{"k": "abcde"}"#, "k", &mut out), None, "longer than the buffer");
        assert_eq!(field(r#"{"k": "abcd"}"#, "k", &mut out), Some("abcd"), "exactly the buffer");
        assert_eq!(field(r#"{"k": "abé"}"#, "k", &mut out), Some("abé"));
        assert_eq!(field(r#"{"k": "abcé"}"#, "k", &mut out), None, "a character that does not fit whole");
    }

    #[test]
    fn a_text_cut_inside_a_character_keeps_what_is_whole() {
        let text = "{\"k\": \"é\"}".as_bytes();
        assert_eq!(utf8_prefix(text), "{\"k\": \"é\"}");
        assert_eq!(utf8_prefix(&text[..8]), "{\"k\": \"");
        assert_eq!(utf8_prefix(&[0xff, b'a']), "");
    }
}
