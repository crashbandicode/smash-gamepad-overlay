"""No game hook of this plugin waits on a flag, and none allocates or opens a file through std.

    python3 -m unittest tools.tests.test_hook_paths

The plugin starts no thread: everything after boot runs inside a game hook, on whichever game thread calls it.
So the rules hold for the whole of `src/`, apart from the lines listed in `BOOT_ONLY` with their reason.
`src/userdata_probe.rs` is left out: it is compiled only with the `diagnostic-pane-userdata` feature.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'src'
SKIP = {'userdata_probe.rs'}

# A hook that waits for another thread can hang the game when that thread is not scheduled.
WAITS = ('SleepThread', 'spin_loop', 'acquire_flag', 'Mutex', 'RwLock', 'Condvar', 'yield_now', 'thread::park',
         'thread::sleep', '.lock()')
# Heap use, and std file access (which builds a C string on the heap for every path).
ALLOCATES = ('format!(', 'println!', 'eprintln!', 'vec![', 'Vec<', 'Vec::', 'String', '.to_string()', '.to_owned()',
             'Box<', 'Box::', 'Rc<', 'Arc<', 'OpenOptions', 'read_to_string', 'std::fs', ' fs::', '(fs::', 'File::',
             'std::io', 'Path::new', 'PathBuf', 'CString')
# (file, text the line contains, why it may stay): code that runs once from `main` at boot, before any hook.
BOOT_ONLY = (
    ('offsets.rs', 'pub(crate) fn display_version() -> String', 'the version string, read once in main'),
    ('offsets.rs', '.to_string()', 'the version string, read once in main'),
    ('layout_merge.rs', 'Box::into_raw(Box::<Scratch>::default())', "the merge's scratch space, allocated once in install"),
    ('layout_merge.rs', '`Box::into_raw` at boot', 'a comment'),
    ('layout_merge.rs', 'std::fs::read_dir(MODS_ROOT)', 'sizing the callback buffer, once in install'),
    ('layout_merge.rs', 'std::fs::metadata(dir.path()', 'sizing the callback buffer, once in install'),
)


def code_lines(path):
    """(line number, text) of a file's lines with `//` comments removed."""
    for number, line in enumerate(path.read_text().splitlines(), 1):
        text = re.sub(r'//.*', '', line)
        if text.strip():
            yield number, text, line


def findings(words):
    out = []
    for path in sorted(SRC.rglob('*.rs')):
        if path.name in SKIP:
            continue
        for number, text, line in code_lines(path):
            for word in words:
                if word in text and not any(path.name == name and marker in line for name, marker, _ in BOOT_ONLY):
                    out.append(f'{path.relative_to(ROOT)}:{number}: {word}: {text.strip()[:90]}')
    return out


class HookPaths(unittest.TestCase):
    def test_no_hook_waits_on_a_flag_or_a_lock(self):
        found = findings(WAITS)
        self.assertEqual(found, [], f'{len(found)} waiting construct(s)')

    def test_no_hook_allocates_or_opens_a_file_through_std(self):
        found = findings(ALLOCATES)
        self.assertEqual(found, [], f'{len(found)} allocating construct(s)')

    def test_every_boot_only_line_still_exists(self):
        for name, marker, why in BOOT_ONLY:
            text = (SRC / name).read_text()
            self.assertIn(marker, text, f'{name}: the allow-list names a line that is gone ({why})')

    def test_the_finalizer_only_calls_the_wait_free_board(self):
        text = (SRC / 'pane_lifetime.rs').read_text()
        body = text[text.index('pub(crate) fn on_pane_finalizing'):]
        body = body[:body.index('\n}\n') + 3]
        self.assertNotIn('try_own', body, 'the finalizer never asks for the owner flag')
        self.assertNotIn('trace', body, 'the finalizer does not log')
        for call in ('.retire(', '.note_finalize('):
            self.assertIn(call, body)


if __name__ == '__main__':
    unittest.main()
