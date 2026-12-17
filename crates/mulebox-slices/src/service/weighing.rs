//! A slot's weights and cap: boosted, yielding to a boosted one (and capped while that one is
//! short of CPU, press.rs), or normal; set again on each level, and for every slot when the
//! boosted set or the cap changes.

use super::{Service, systemd_failed};
use crate::Refusal;
use crate::names::Slot;
use crate::press::{self, CAP_US, NO_CAP};
use crate::protocol::Level;
use crate::systemd::{BOOSTED, NORMAL, Property, Systemd, YIELD_CPU, YIELD_IO};

impl<S: Systemd> Service<S> {
    pub(super) fn weigh(
        &mut self,
        unit: &str,
        (cpu, io, cap): (u64, u64, u64),
    ) -> Result<(), Refusal> {
        let properties = vec![
            Property::CpuWeight(cpu),
            Property::IoWeight(io),
            Property::CpuQuotaPerSecUSec(cap),
        ];
        self.systemd
            .set_properties(unit, properties)
            .map_err(systemd_failed)
    }

    /// A slot's weights and cap now: boosted, yielding to a boosted one (capped while it is
    /// short), or normal.
    pub(super) fn weights(&self, slice: &str) -> (u64, u64, u64) {
        if self.boosted.contains(slice) {
            (BOOSTED, BOOSTED, NO_CAP)
        } else if self.boosted.is_empty() {
            (NORMAL, NORMAL, NO_CAP)
        } else if self.capped {
            (YIELD_CPU, YIELD_IO, CAP_US)
        } else {
            (YIELD_CPU, YIELD_IO, NO_CAP)
        }
    }

    /// Decides the cap again from the kernel's readings, and weighs every slot when it changes.
    pub(super) fn press(&mut self) -> Result<(), Refusal> {
        let waiting = self
            .boosted
            .clone()
            .iter()
            .filter_map(|b| self.gauge.waiting_pct(b))
            .reduce(f64::max);
        let idle = self.gauge.idle_cores();
        let capped = !self.boosted.is_empty() && press::decide(self.capped, waiting, idle);
        if capped == self.capped {
            return Ok(());
        }
        self.capped = capped;
        self.reweigh()
    }

    /// Takes a slot's level and weighs it; when the boosted set changes, every slot.
    pub(super) fn mark(&mut self, slice: &str, level: Level) -> Result<(), Refusal> {
        let changed = if level == Level::Boosted {
            self.boosted.insert(slice.to_owned())
        } else {
            self.boosted.remove(slice)
        };
        if changed {
            self.reweigh()
        } else {
            self.weigh(slice, self.weights(slice))
        }
    }

    /// Every loaded slot's slice at its weights, forgetting boosts of slots gone.
    pub(super) fn reweigh(&mut self) -> Result<(), Refusal> {
        let slices: Vec<String> = self
            .units()?
            .into_iter()
            .filter(|u| Slot::of_unit(&u.name).is_some_and(|s| s.slice() == u.name))
            .map(|u| u.name)
            .collect();
        self.boosted.retain(|b| slices.contains(b));
        if self.boosted.is_empty() {
            self.capped = false; // no boost, no cap
        }
        for slice in &slices {
            self.weigh(slice, self.weights(slice))?;
        }
        Ok(())
    }
}
