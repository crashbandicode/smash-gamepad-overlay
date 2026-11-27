//! Lock-free handoff between the pane finalizer and the routines that use cached panes.
//!
//! Up to v0.4.0 the finalizer and the routines shared a flag that each side waited for (a bounded spin, then a
//! 1 us sleep in a loop). A game hook must not wait on a flag another thread holds: if the holder is not
//! scheduled, the waiter's task never ends. Here nobody waits:
//!
//! - **The finalizer** (`RetireBoard::retire`, `AtomicCoverage::note_finalize`) only reads and writes atomics.
//!   It never takes the owner flag and has no loop that depends on another thread, so a retirement is always
//!   recorded, whatever any routine is doing.
//! - **A routine** (capture, update, reset) asks for the owner flag once (`RetireBoard::try_own`). When another
//!   routine holds it, the routine skips this call; a reset leaves a request the next owner applies.
//! - **The owner** applies what finalizers recorded before it touches a cached pane (`Owner::slot_retired`),
//!   and checks again before each pane (`RetireBoard::epoch`).
//!
//! A newly cached entry is published with `Owner::publish`: the addresses, then the generation, then one more
//! read of the epoch. The finalizer adds to the epoch before it scans. All four steps are sequentially
//! consistent, so either the finalizer's scan sees the entry or the owner's read sees the epoch move and
//! withdraws the entry.
//!
//! What this cannot give: the old wait also kept a pane from being freed while a routine was in the middle of
//! writing it. Without a wait, a routine that is descheduled inside one pane write can finish that write after
//! the pane was finalized on another thread. `retired_while_owned` counts how often a finalizer marked an
//! entry while a routine held the owner flag.

use core::sync::atomic::{AtomicBool, AtomicU32, AtomicU64, Ordering};

use crate::{CaptureNote, WatchSummary, MAX_WATCHED_CHILDREN, WATCHLIST_CAP};

/// Cached entries the board can hold (the plugin's HUD cache slots).
pub const BOARD_SLOTS: usize = 3;
/// Addresses per entry: the skin root and its children.
pub const BOARD_ENTRIES: usize = MAX_WATCHED_CHILDREN + 1;

const ORDER: Ordering = Ordering::SeqCst;

pub struct RetireBoard {
    epoch: AtomicU64,
    owner: AtomicBool,
    reset: AtomicBool,
    next_generation: AtomicU64,
    generation: [AtomicU64; BOARD_SLOTS],
    retired: [AtomicU64; BOARD_SLOTS],
    entries: [[AtomicU64; BOARD_ENTRIES]; BOARD_SLOTS],
    retired_while_owned: AtomicU64,
    busy_routines: AtomicU64,
}

/// The right to read and change the cached entries, held by one routine at a time.
pub struct Owner<'a> {
    board: &'a RetireBoard,
}

impl RetireBoard {
    pub const fn new() -> Self {
        Self {
            epoch: AtomicU64::new(0),
            owner: AtomicBool::new(false),
            reset: AtomicBool::new(false),
            next_generation: AtomicU64::new(1),
            generation: [const { AtomicU64::new(0) }; BOARD_SLOTS],
            retired: [const { AtomicU64::new(0) }; BOARD_SLOTS],
            entries: [const { [const { AtomicU64::new(0) }; BOARD_ENTRIES] }; BOARD_SLOTS],
            retired_while_owned: AtomicU64::new(0),
            busy_routines: AtomicU64::new(0),
        }
    }

    /// Counts every finalize, matching or not. A routine compares it with the value it read earlier.
    pub fn epoch(&self) -> u64 {
        self.epoch.load(ORDER)
    }

    /// The finalizer's whole part: count the finalize, then mark every entry that holds `address`.
    /// Returns how many entries were marked. Never waits and takes no flag.
    pub fn retire(&self, address: u64) -> usize {
        self.epoch.fetch_add(1, ORDER);
        if address == 0 {
            return 0;
        }
        let mut marked = 0;
        for slot in 0..BOARD_SLOTS {
            let generation = self.generation[slot].load(ORDER);
            if generation == 0 {
                continue;
            }
            if self.entries[slot]
                .iter()
                .any(|entry| entry.load(ORDER) == address)
            {
                // The entry changed under the scan: mark whatever the slot holds next rather than lose it.
                let mark = if self.generation[slot].load(ORDER) == generation {
                    generation
                } else {
                    u64::MAX
                };
                self.retired[slot].fetch_max(mark, ORDER);
                marked += 1;
            }
        }
        if marked > 0 && self.owner.load(Ordering::Relaxed) {
            self.retired_while_owned.fetch_add(1, Ordering::Relaxed);
        }
        marked
    }

    /// One attempt, no waiting. `None` when another routine holds the flag.
    pub fn try_own(&self) -> Option<Owner<'_>> {
        if self
            .owner
            .compare_exchange(false, true, Ordering::Acquire, Ordering::Relaxed)
            .is_ok()
        {
            Some(Owner { board: self })
        } else {
            self.busy_routines.fetch_add(1, Ordering::Relaxed);
            None
        }
    }

    /// A reset that could not own the board: the next owner clears every entry.
    pub fn request_reset(&self) {
        self.reset.store(true, ORDER);
    }

    /// Times a finalizer marked an entry while a routine held the owner flag.
    pub fn retired_while_owned(&self) -> u64 {
        self.retired_while_owned.load(Ordering::Relaxed)
    }

    /// Times a routine skipped its work because another routine held the owner flag.
    pub fn busy_routines(&self) -> u64 {
        self.busy_routines.load(Ordering::Relaxed)
    }
}

impl Default for RetireBoard {
    fn default() -> Self {
        Self::new()
    }
}

impl Owner<'_> {
    /// Whether a reset was requested since the last owner asked. Clears the request.
    pub fn take_reset(&self) -> bool {
        self.board.reset.swap(false, ORDER)
    }

    /// Whether a finalizer marked what `slot` holds now. The caller then drops its entry and calls `clear`.
    pub fn slot_retired(&self, slot: usize) -> bool {
        let generation = self.board.generation[slot].load(ORDER);
        generation != 0 && self.board.retired[slot].load(ORDER) >= generation
    }

    /// Publish the addresses of a newly cached entry. `epoch_before` is `RetireBoard::epoch` read before the
    /// addresses were looked up. Returns false, with the slot cleared, when a finalize began since then.
    pub fn publish(&self, slot: usize, root: u64, children: &[u64], epoch_before: u64) -> bool {
        let board = self.board;
        board.generation[slot].store(0, ORDER);
        let row = &board.entries[slot];
        row[0].store(root, ORDER);
        for (index, entry) in row.iter().enumerate().skip(1) {
            entry.store(children.get(index - 1).copied().unwrap_or(0), ORDER);
        }
        let generation = board.next_generation.fetch_add(1, Ordering::Relaxed);
        board.generation[slot].store(generation, ORDER);
        if board.epoch.load(ORDER) != epoch_before {
            self.clear(slot);
            return false;
        }
        true
    }

    /// Forget what `slot` holds. Finalizers no longer match it.
    pub fn clear(&self, slot: usize) {
        self.board.generation[slot].store(0, ORDER);
        for entry in &self.board.entries[slot] {
            entry.store(0, ORDER);
        }
        self.board.retired[slot].store(0, ORDER);
    }

    /// Whether `slot` has published addresses.
    pub fn is_published(&self, slot: usize) -> bool {
        self.board.generation[slot].load(ORDER) != 0
    }
}

impl Drop for Owner<'_> {
    fn drop(&mut self) {
        self.board.owner.store(false, Ordering::Release);
    }
}

/// `CoverageWatch` with atomics: the routines add captured addresses, the finalizer retires them, and neither
/// waits. One routine at a time calls `note_capture` (it holds the board's owner flag).
pub struct AtomicCoverage {
    addresses: [AtomicU64; WATCHLIST_CAP],
    owners: [AtomicU64; WATCHLIST_CAP],
    stored: AtomicU64,
    retired_matches: AtomicU64,
    alias_observations: AtomicU64,
    overflow: AtomicBool,
}

impl AtomicCoverage {
    pub const fn new() -> Self {
        Self {
            addresses: [const { AtomicU64::new(0) }; WATCHLIST_CAP],
            owners: [const { AtomicU64::new(0) }; WATCHLIST_CAP],
            stored: AtomicU64::new(0),
            retired_matches: AtomicU64::new(0),
            alias_observations: AtomicU64::new(0),
            overflow: AtomicBool::new(false),
        }
    }

    pub fn note_capture(&self, address: u64, owner_token: u64) -> CaptureNote {
        if address == 0 {
            return CaptureNote::IgnoredNull;
        }
        for (record, owner) in self.addresses.iter().zip(&self.owners) {
            if record.load(ORDER) == address {
                if owner.load(Ordering::Relaxed) != owner_token {
                    self.alias_observations.fetch_add(1, Ordering::Relaxed);
                }
                return CaptureNote::AlreadyLive;
            }
        }
        for (record, owner) in self.addresses.iter().zip(&self.owners) {
            if record.load(ORDER) == 0 {
                owner.store(owner_token, Ordering::Relaxed);
                record.store(address, ORDER);
                self.stored.fetch_add(1, Ordering::Relaxed);
                return CaptureNote::Stored;
            }
        }
        self.overflow.store(true, Ordering::Relaxed);
        CaptureNote::Overflow
    }

    /// The finalizer's part: retire every live record of `address`. Never waits.
    pub fn note_finalize(&self, address: u64) -> usize {
        if address == 0 {
            return 0;
        }
        let mut matched = 0;
        for record in &self.addresses {
            if record.load(ORDER) == address
                && record
                    .compare_exchange(address, 0, ORDER, Ordering::Relaxed)
                    .is_ok()
            {
                matched += 1;
                self.retired_matches.fetch_add(1, Ordering::Relaxed);
            }
        }
        matched
    }

    /// Whether a captured address found no free record: the coverage count is then incomplete.
    pub fn overflowed(&self) -> bool {
        self.overflow.load(Ordering::Relaxed)
    }

    pub fn summary(&self) -> WatchSummary {
        let mut live_sample = [0u64; 8];
        let mut live_sample_len = 0;
        let mut live = 0;
        for record in &self.addresses {
            let address = record.load(ORDER);
            if address == 0 {
                continue;
            }
            live += 1;
            if live_sample_len < live_sample.len() {
                live_sample[live_sample_len] = address;
                live_sample_len += 1;
            }
        }
        WatchSummary {
            stored: self.stored.load(Ordering::Relaxed),
            retired_matches: self.retired_matches.load(Ordering::Relaxed),
            alias_observations: self.alias_observations.load(Ordering::Relaxed),
            overflow: self.overflow.load(Ordering::Relaxed),
            live,
            live_sample,
            live_sample_len,
        }
    }
}

impl Default for AtomicCoverage {
    fn default() -> Self {
        Self::new()
    }
}

/// The first `CAP` retirements of cached entries, kept for the log. The finalizer claims a place with one
/// `fetch_add`; a routine reads the places that are complete.
pub struct RetireNotes<const CAP: usize> {
    claimed: AtomicU32,
    ready: [AtomicBool; CAP],
    address: [AtomicU64; CAP],
    slots: [AtomicU32; CAP],
    thread: [AtomicU64; CAP],
    flushed: AtomicU32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct RetireNote {
    pub address: u64,
    pub slots: u32,
    pub thread: u64,
}

impl<const CAP: usize> RetireNotes<CAP> {
    pub const fn new() -> Self {
        Self {
            claimed: AtomicU32::new(0),
            ready: [const { AtomicBool::new(false) }; CAP],
            address: [const { AtomicU64::new(0) }; CAP],
            slots: [const { AtomicU32::new(0) }; CAP],
            thread: [const { AtomicU64::new(0) }; CAP],
            flushed: AtomicU32::new(0),
        }
    }

    /// The finalizer's part. Notes beyond the capacity are dropped (they are a log aid, not the retirement).
    pub fn push(&self, note: RetireNote) {
        if self.claimed.load(Ordering::Relaxed) as usize >= CAP {
            return;
        }
        let index = self.claimed.fetch_add(1, Ordering::Relaxed) as usize;
        if index >= CAP {
            return;
        }
        self.address[index].store(note.address, Ordering::Relaxed);
        self.slots[index].store(note.slots, Ordering::Relaxed);
        self.thread[index].store(note.thread, Ordering::Relaxed);
        self.ready[index].store(true, Ordering::Release);
    }

    /// Whether a complete note has not been taken yet.
    pub fn pending(&self) -> bool {
        let next = self.flushed.load(Ordering::Relaxed) as usize;
        next < CAP && self.ready[next].load(Ordering::Acquire)
    }

    /// The next complete note, once. Two routines calling at once may both skip it for now; none is lost.
    pub fn take(&self) -> Option<RetireNote> {
        let next = self.flushed.load(Ordering::Relaxed);
        let index = next as usize;
        if index >= CAP || !self.ready[index].load(Ordering::Acquire) {
            return None;
        }
        self.flushed
            .compare_exchange(next, next + 1, Ordering::Relaxed, Ordering::Relaxed)
            .ok()?;
        Some(RetireNote {
            address: self.address[index].load(Ordering::Relaxed),
            slots: self.slots[index].load(Ordering::Relaxed),
            thread: self.thread[index].load(Ordering::Relaxed),
        })
    }
}

impl<const CAP: usize> Default for RetireNotes<CAP> {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::Arc;
    use std::thread;

    const ROOT: u64 = 0x1000;
    const CHILDREN: [u64; 3] = [0x1100, 0x1200, 0x1300];

    #[test]
    fn retire_never_waits_while_a_routine_owns_the_board() {
        let board = RetireBoard::new();
        let owner = board.try_own().expect("free board");
        assert!(owner.publish(0, ROOT, &CHILDREN, board.epoch()));
        // The owner flag is held for the whole call: a finalizer that waited for it would never return.
        assert_eq!(board.retire(0x1200), 1);
        assert_eq!(board.retired_while_owned(), 1);
        assert!(owner.slot_retired(0), "the owner sees it before its next pane");
    }

    #[test]
    fn a_retirement_while_owned_is_applied_by_the_next_owner() {
        let board = RetireBoard::new();
        {
            let owner = board.try_own().unwrap();
            assert!(owner.publish(1, ROOT, &CHILDREN, board.epoch()));
            assert_eq!(board.retire(ROOT), 1);
        }
        let owner = board.try_own().expect("released on drop");
        assert!(owner.slot_retired(1));
        assert!(!owner.slot_retired(0));
        owner.clear(1);
        assert!(!owner.slot_retired(1));
        assert!(!owner.is_published(1));
    }

    #[test]
    fn a_second_routine_does_not_wait_and_a_reset_is_left_for_the_owner() {
        let board = RetireBoard::new();
        let owner = board.try_own().unwrap();
        assert!(board.try_own().is_none());
        assert_eq!(board.busy_routines(), 1);
        board.request_reset();
        assert!(owner.take_reset());
        assert!(!owner.take_reset(), "taken once");
    }

    #[test]
    fn an_unrelated_or_null_address_marks_nothing_but_counts_the_finalize() {
        let board = RetireBoard::new();
        let owner = board.try_own().unwrap();
        assert!(owner.publish(0, ROOT, &CHILDREN, board.epoch()));
        let before = board.epoch();
        assert_eq!(board.retire(0x9999), 0);
        assert_eq!(board.retire(0), 0);
        assert_eq!(board.epoch(), before + 2);
        assert!(!owner.slot_retired(0));
    }

    #[test]
    fn publish_is_withdrawn_when_a_finalize_began_during_the_lookup() {
        let board = RetireBoard::new();
        let owner = board.try_own().unwrap();
        let before = board.epoch();
        board.retire(0x4444); // any finalize, on any pane, after the lookup started
        assert!(!owner.publish(0, ROOT, &CHILDREN, before));
        assert!(!owner.is_published(0));
        assert_eq!(board.retire(ROOT), 0, "a withdrawn entry is not watched");
    }

    #[test]
    fn a_mark_for_an_earlier_entry_does_not_retire_what_the_slot_holds_now() {
        let board = RetireBoard::new();
        let owner = board.try_own().unwrap();
        assert!(owner.publish(0, ROOT, &CHILDREN, board.epoch()));
        assert_eq!(board.retire(ROOT), 1);
        assert!(owner.publish(0, 0x2000, &[0x2100], board.epoch()));
        assert!(!owner.slot_retired(0));
        assert_eq!(board.retire(0x2100), 1);
        assert!(owner.slot_retired(0));
    }

    #[test]
    fn every_child_position_is_matched_and_the_rest_of_the_row_is_cleared() {
        let board = RetireBoard::new();
        let owner = board.try_own().unwrap();
        let full: Vec<u64> = (0..MAX_WATCHED_CHILDREN as u64).map(|n| 0x5000 + n * 8).collect();
        assert!(owner.publish(2, ROOT, &full, board.epoch()));
        assert_eq!(board.retire(*full.last().unwrap()), 1);
        owner.clear(2);
        assert!(owner.publish(2, ROOT, &CHILDREN, board.epoch()));
        assert_eq!(board.retire(*full.last().unwrap()), 0, "left over from the longer entry");
    }

    /// Finalizers on other threads against a routine that publishes, checks and clears. Whenever a publish
    /// stands, a later finalize of one of its addresses is seen by the owner: no retirement is lost.
    #[test]
    fn concurrent_finalizers_are_never_lost() {
        let board = Arc::new(RetireBoard::new());
        let rounds = 20_000u64;
        let finalizers: Vec<_> = (0..3)
            .map(|worker| {
                let board = Arc::clone(&board);
                thread::spawn(move || {
                    for round in 0..rounds {
                        board.retire(0x10_0000 + ((round + worker) % 64) * 16);
                    }
                })
            })
            .collect();
        let mut published = 0u64;
        let mut withdrawn = 0u64;
        for round in 0..rounds {
            let owner = board.try_own().expect("one routine in this test");
            let root = 0x20_0000 + round * 16;
            let before = board.epoch();
            if owner.publish(0, root, &[root + 1, root + 2], before) {
                published += 1;
                // This thread now plays the finalizer of its own pane, as a different game thread would.
                assert_eq!(board.retire(root + 2), 1);
                assert!(owner.slot_retired(0), "round {round}");
            } else {
                withdrawn += 1;
                assert!(!owner.is_published(0));
            }
            owner.clear(0);
        }
        for finalizer in finalizers {
            finalizer.join().unwrap();
        }
        assert_eq!(published + withdrawn, rounds);
        assert!(board.epoch() >= 3 * rounds);
    }

    /// The publish race itself: a finalizer of the entry's own address runs on another thread while the owner
    /// publishes. Either the publish is withdrawn or the mark is there: never a standing, unmarked entry.
    #[test]
    fn a_finalize_racing_a_publish_is_seen_by_one_side() {
        for round in 0..4_000u64 {
            let board = Arc::new(RetireBoard::new());
            let address = 0x30_0000 + round * 8;
            let racer = {
                let board = Arc::clone(&board);
                thread::spawn(move || board.retire(address))
            };
            let owner = board.try_own().unwrap();
            let before = board.epoch();
            let stands = owner.publish(0, address, &[], before);
            let marked = racer.join().unwrap();
            if stands {
                assert!(
                    owner.slot_retired(0) || board.epoch() == before,
                    "round {round}: the entry stands unmarked after a finalize (marked {marked})"
                );
            }
        }
    }

    #[test]
    fn coverage_counts_like_the_locked_watch() {
        let watch = AtomicCoverage::new();
        assert_eq!(watch.note_capture(0, 1), CaptureNote::IgnoredNull);
        assert_eq!(watch.note_capture(0x10, 1), CaptureNote::Stored);
        assert_eq!(watch.note_capture(0x10, 1), CaptureNote::AlreadyLive);
        assert_eq!(watch.note_capture(0x10, 2), CaptureNote::AlreadyLive);
        assert_eq!(watch.note_capture(0x20, 1), CaptureNote::Stored);
        assert_eq!(watch.note_finalize(0x10), 1);
        assert_eq!(watch.note_finalize(0x10), 0);
        assert_eq!(watch.note_finalize(0), 0);
        let summary = watch.summary();
        assert_eq!((summary.stored, summary.retired_matches, summary.alias_observations), (2, 1, 1));
        assert_eq!((summary.live, summary.live_sample_len, summary.live_sample[0]), (1, 1, 0x20));
        assert!(!summary.overflow);
        for n in 0..WATCHLIST_CAP as u64 {
            watch.note_capture(0x1000 + n, 1);
        }
        assert!(watch.summary().overflow);
        assert_eq!(watch.note_capture(0x10, 3), CaptureNote::Overflow, "a retired place was reused first");
    }

    #[test]
    fn retire_notes_keep_the_first_ones_and_hand_each_out_once() {
        let notes: RetireNotes<2> = RetireNotes::new();
        assert!(!notes.pending());
        assert_eq!(notes.take(), None);
        for n in 1..=3u64 {
            notes.push(RetireNote { address: n, slots: 1, thread: 7 });
        }
        assert!(notes.pending());
        assert_eq!(notes.take().map(|note| note.address), Some(1));
        assert_eq!(notes.take().map(|note| note.address), Some(2));
        assert_eq!(notes.take(), None);
        assert!(!notes.pending());
    }
}
