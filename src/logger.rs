//! The plugin's log: the kernel debug stream and a file on the SD card.
//!
//! Every line is written from a game hook or from `main`, so nothing here uses the heap: a line is formatted
//! into a buffer on the stack (longer text is cut) and appended through `nn::fs`.

use core::fmt::{self, Write};

use crate::config::{LOG_PATH_C, PLUGIN_NAME};
use crate::sdfile;

const LINE_CAP: usize = 640;

struct Line {
    bytes: [u8; LINE_CAP],
    len: usize,
}

impl Write for Line {
    fn write_str(&mut self, text: &str) -> fmt::Result {
        // One byte stays free for the newline.
        let room = LINE_CAP - 1 - self.len;
        let mut take = text.len().min(room);
        while !text.is_char_boundary(take) {
            take -= 1;
        }
        self.bytes[self.len..self.len + take].copy_from_slice(&text.as_bytes()[..take]);
        self.len += take;
        Ok(())
    }
}

fn line(args: fmt::Arguments<'_>) -> Line {
    let mut line = Line {
        bytes: [0; LINE_CAP],
        len: 0,
    };
    let _ = line.write_fmt(format_args!("{PLUGIN_NAME}: {args}"));
    line
}

pub(crate) fn reset_trace_file() {
    let mut line = line(format_args!("log start"));
    line.bytes[line.len] = b'\n';
    sdfile::replace(LOG_PATH_C, &line.bytes[..line.len + 1]);
}

/// One log line from format arguments. Use the `trace!` macro.
pub(crate) fn trace_args(args: fmt::Arguments<'_>) {
    let mut line = line(args);
    line.bytes[line.len] = b'\n';
    let bytes = &line.bytes[..line.len + 1];
    // Horizon OutputDebugString consumes this buffer synchronously. Skyline's
    // TCP logger would allocate a queued copy here on the hook thread.
    unsafe {
        core::arch::asm!(
            "svc 0x27",
            inlateout("x0") bytes.as_ptr() => _, in("x1") bytes.len(),
            clobber_abi("C"), options(nostack),
        );
    }
    sdfile::append(LOG_PATH_C, bytes);
}

pub(crate) fn trace(message: &str) {
    trace_args(format_args!("{message}"));
}

/// `trace!("text {value}")`: a log line formatted on the stack.
macro_rules! trace {
    ($($arg:tt)*) => {
        $crate::logger::trace_args(format_args!($($arg)*))
    };
}

/// Bytes as two hex digits each, separated by spaces.
pub(crate) struct HexBytes<'a>(pub &'a [u8]);

impl fmt::Display for HexBytes<'_> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        for (index, byte) in self.0.iter().enumerate() {
            if index > 0 {
                f.write_str(" ")?;
            }
            f.write_fmt(format_args!("{byte:02x}"))?;
        }
        Ok(())
    }
}

pub(crate) struct StartupBanner<'a> {
    pub build_id: &'a str,
    pub git_change_count: u32,
    pub local_build_number: u64,
    pub display_version: &'a str,
    pub logical_control_count: usize,
    pub active_skin: &'a str,
    pub built_in_skin_count: usize,
    pub asset_metadata_count: usize,
}

pub(crate) fn log_startup_banner(banner: StartupBanner<'_>) {
    trace("starting P1 input overlay");
    trace!("build {}", banner.build_id);
    trace!(
        "git change count {} local build {}",
        banner.git_change_count,
        banner.local_build_number
    );
    trace!("Smash display version {}", banner.display_version);
    trace!("registered {} logical controls", banner.logical_control_count);
    trace!(
        "active skin '{}' ({} built-in skins available)",
        banner.active_skin,
        banner.built_in_skin_count
    );
    trace!(
        "registered {} skin asset metadata entries",
        banner.asset_metadata_count
    );
}
