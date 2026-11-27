//! SD card files through `nn::fs` with the caller's buffers.
//!
//! std's file calls build a C string on the heap for every path. Everything here takes a `&CStr` constant and
//! a buffer the caller owns, so it can be used from a game hook.

use core::ffi::CStr;
use skyline::nn::fs as nnfs;

/// Whether a file or directory is at `path`.
pub(crate) fn exists(path: &CStr) -> bool {
    let mut kind: nnfs::DirectoryEntryType = 0;
    // SAFETY: `path` is NUL-terminated and `kind` is a valid place for the answer.
    unsafe { nnfs::GetEntryType(&mut kind, path.as_ptr().cast()) == 0 }
}

/// Read the start of the file into `buffer`. Returns the bytes read and the file's size, or `nn::fs`'s result.
pub(crate) fn read(path: &CStr, buffer: &mut [u8]) -> Result<(usize, usize), u32> {
    // SAFETY: the handle is opened here, used only while open, and closed on every path.
    unsafe {
        let mut handle: nnfs::FileHandle = core::mem::zeroed();
        let opened = nnfs::OpenFile(
            &mut handle,
            path.as_ptr().cast(),
            nnfs::OpenMode_OpenMode_Read as i32,
        );
        if opened != 0 {
            return Err(opened);
        }
        let mut size = 0i64;
        let mut read = 0u64;
        let mut result = nnfs::GetFileSize(&mut size, handle);
        if result == 0 {
            let want = (size.max(0) as u64).min(buffer.len() as u64);
            result = nnfs::ReadFile1(&mut read, handle, 0, buffer.as_mut_ptr().cast(), want);
        }
        nnfs::CloseFile(handle);
        if result == 0 {
            Ok((read as usize, size.max(0) as usize))
        } else {
            Err(result)
        }
    }
}

/// Append `bytes` to the file, creating it when it is not there. A failure is dropped: this is the log.
pub(crate) fn append(path: &CStr, bytes: &[u8]) {
    // SAFETY: as in `read`.
    unsafe {
        let mode = (nnfs::OpenMode_OpenMode_Write | nnfs::OpenMode_OpenMode_Append) as i32;
        let mut handle: nnfs::FileHandle = core::mem::zeroed();
        if nnfs::OpenFile(&mut handle, path.as_ptr().cast(), mode) != 0 {
            if nnfs::CreateFile(path.as_ptr().cast(), 0) != 0
                || nnfs::OpenFile(&mut handle, path.as_ptr().cast(), mode) != 0
            {
                return;
            }
        }
        let mut size = 0i64;
        if nnfs::GetFileSize(&mut size, handle) == 0 {
            let option = nnfs::WriteOption {
                flags: nnfs::WriteOptionFlag_WriteOptionFlag_Flush as i32,
            };
            let _ = nnfs::WriteFile(
                handle,
                size,
                bytes.as_ptr().cast(),
                bytes.len() as u64,
                &option,
            );
        }
        nnfs::CloseFile(handle);
    }
}

/// Start the file over with `bytes` as its whole content.
pub(crate) fn replace(path: &CStr, bytes: &[u8]) {
    // SAFETY: `path` is NUL-terminated.
    unsafe {
        let _ = nnfs::DeleteFile(path.as_ptr().cast());
    }
    append(path, bytes);
}
