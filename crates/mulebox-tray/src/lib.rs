//! mulebox in a Linux desktop's bar (docs/design.md, mulebox in the desktop's bar). It holds no
//! logic of its own: `mulebox status --bar --menu --follow` says which icon and which rows, and
//! this draws them where the desktop keeps its icons.

pub mod app;
pub mod bus;
pub mod feed;
pub mod feeder;
pub mod held;
pub mod icons;
pub mod menu;
pub mod mulebox;
pub mod png;
pub mod raster;
pub mod shown;
pub mod silence;
pub mod trouble;
