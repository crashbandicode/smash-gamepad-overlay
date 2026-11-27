//! Counts heap allocations made by a thread while it is inside one of the plugin's hooks.
//!
//! No hook may use the heap. The count is part of every diagnostic line (`hook_heap_allocations=`), so a log
//! from a real session shows whether one did.

use core::sync::atomic::{AtomicU64, Ordering};
use skyline::nn::os::GetCurrentThread;
use std::alloc::{GlobalAlloc, Layout, System};

const THREADS: usize = 8;

static IN_HOOK: [AtomicU64; THREADS] = [const { AtomicU64::new(0) }; THREADS];
static ACTIVE: AtomicU64 = AtomicU64::new(0);
static ALLOCATIONS: AtomicU64 = AtomicU64::new(0);

/// Marks the calling thread as inside a hook until it is dropped.
pub(crate) struct HookScope {
    place: usize,
}

/// Call first in every hook. With more than `THREADS` hooks running at once the extra ones are not counted.
pub(crate) fn enter() -> HookScope {
    let thread = current_thread();
    for (place, slot) in IN_HOOK.iter().enumerate() {
        if slot
            .compare_exchange(0, thread, Ordering::AcqRel, Ordering::Relaxed)
            .is_ok()
        {
            ACTIVE.fetch_add(1, Ordering::AcqRel);
            return HookScope { place };
        }
    }
    HookScope { place: THREADS }
}

impl Drop for HookScope {
    fn drop(&mut self) {
        if let Some(slot) = IN_HOOK.get(self.place) {
            ACTIVE.fetch_sub(1, Ordering::AcqRel);
            slot.store(0, Ordering::Release);
        }
    }
}

/// Allocations made inside hooks since boot.
pub(crate) fn allocations() -> u64 {
    ALLOCATIONS.load(Ordering::Relaxed)
}

fn current_thread() -> u64 {
    // SAFETY: returns the calling thread's handle; nothing is dereferenced here.
    let thread = unsafe { GetCurrentThread() as u64 };
    thread.max(1)
}

fn note() {
    if ACTIVE.load(Ordering::Acquire) == 0 {
        return;
    }
    let thread = current_thread();
    if IN_HOOK
        .iter()
        .any(|slot| slot.load(Ordering::Acquire) == thread)
    {
        ALLOCATIONS.fetch_add(1, Ordering::Relaxed);
    }
}

struct Counting;

// SAFETY: every call goes to the system allocator unchanged; `note` only reads and adds to atomics.
unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        note();
        System.alloc(layout)
    }

    unsafe fn dealloc(&self, pointer: *mut u8, layout: Layout) {
        System.dealloc(pointer, layout);
    }

    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
        note();
        System.alloc_zeroed(layout)
    }

    unsafe fn realloc(&self, pointer: *mut u8, layout: Layout, new_size: usize) -> *mut u8 {
        note();
        System.realloc(pointer, layout, new_size)
    }
}

#[global_allocator]
static ALLOCATOR: Counting = Counting;
