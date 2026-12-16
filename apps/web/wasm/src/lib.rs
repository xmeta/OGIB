//! Public development client adapter; never an official evaluator.
use ogib::{Action, Domain, Episode, Error, Observation, Status};
use std::cell::RefCell;

struct Game {
    episode: Episode,
    last: Result<Observation, Error>,
}
thread_local! {
    static GAME: RefCell<Option<Game>> = const { RefCell::new(None) };
}

// ABI v1: numeric fields only. Seeds use two unsigned 32-bit halves.
// A rejected transport call leaves the current session unchanged.
#[no_mangle]
pub extern "C" fn ogib_abi() -> u32 { 1 }

#[no_mangle]
pub extern "C" fn ogib_start(domain: u32, low: u32, high: u32, budget: u32) -> u32 {
    let domain = match domain {
        0 => Domain::Abstract, 1 => Domain::Causal,
        2 => Domain::Memory, 3 => Domain::Engineering,
        _ => return 0,
    };
    if budget > 256 { return 0; }
    let seed = (u64::from(high) << 32) | u64::from(low);
    let episode = Episode::new(domain, seed, budget);
    let last = Ok(episode.observe());
    GAME.with(|g| *g.borrow_mut() = Some(Game { episode, last }));
    1
}

// 0 observe, 1 probe, 2 advance, 3 submit. Observe consumes no action.
#[no_mangle]
pub extern "C" fn ogib_act(kind: u32, value: u32) -> u32 {
    let action = match kind {
        0 if value == 0 => None,
        1 => Some(Action::Probe(value)),
        2 if value == 0 => Some(Action::Advance),
        3 => Some(Action::Submit(value)),
        _ => return 0,
    };
    GAME.with(|g| {
        let mut g = g.borrow_mut();
        let Some(g) = g.as_mut() else { return 0; };
        g.last = match action {
            Some(a) => g.episode.act(a).response,
            None => Ok(g.episode.observe()),
        };
        1
    })
}

// Field 0: initialized; 1: status; 2: used; 3: observation kind;
// 4: error; 5..9: observation payload. Unused fields are zero.
// Status 1 running, 2 passed, 3 failed, 4 exhausted.
// Observation 1 abstract, 2 causal, 3 memory, 4 engineering, 5 value, 6 terminal.
// Error 1 invalid action, 2 terminal, 3 budget. Error observations have kind 0.
#[no_mangle]
pub extern "C" fn ogib_read(field: u32) -> u32 {
    GAME.with(|g| {
        let g = g.borrow();
        let Some(g) = g.as_ref() else { return 0; };
        match field {
            0 => 1,
            1 => match g.episode.status() {
                Status::Running => 1, Status::Passed => 2,
                Status::Failed => 3, Status::Exhausted => 4,
            },
            2 => g.episode.report().used,
            3 => match &g.last {
                Ok(Observation::Abstract { .. }) => 1,
                Ok(Observation::Causal { .. }) => 2,
                Ok(Observation::Memory { .. }) => 3,
                Ok(Observation::Engineering { .. }) => 4,
                Ok(Observation::Value(_)) => 5,
                Ok(Observation::Terminal) => 6,
                Err(_) => 0,
            },
            4 => match &g.last {
                Err(Error::InvalidAction) => 1, Err(Error::Terminal) => 2,
                Err(Error::Budget) => 3, Ok(_) => 0,
            },
            5..=9 => match &g.last {
                Ok(Observation::Abstract { examples: [(x,y),(u,v)], target }) =>
                    [*x,*y,*u,*v,*target][(field-5) as usize],
                Ok(Observation::Causal { target }) if field == 5 => *target,
                Ok(Observation::Memory { event, index, target_key }) => {
                    let (present,k,v) = event.map_or((0,0,0), |(k,v)| (1,k,v));
                    [*index,*target_key,present,k,v][(field-5) as usize]
                }
                Ok(Observation::Engineering { demand, max_capacity }) =>
                    [*demand,*max_capacity,0,0,0][(field-5) as usize],
                Ok(Observation::Value(v)) if field == 5 => *v,
                _ => 0,
            },
            _ => 0,
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn golden_and_boundaries() {
        assert_eq!(ogib_act(0,0),0);
        assert_eq!(ogib_start(1,42,0,2),1);
        assert_eq!((ogib_read(1),ogib_read(3),ogib_read(5)),(1,2,5));
        assert_eq!(ogib_act(1,0),1);
        assert_eq!((ogib_read(1),ogib_read(2),ogib_read(5)),(1,1,0));
        assert_eq!(ogib_act(1,1),1);
        assert_eq!((ogib_read(1),ogib_read(2),ogib_read(3),ogib_read(5)),(4,2,5,6));
        assert_eq!(ogib_act(3,30),1);
        assert_eq!((ogib_read(1),ogib_read(2),ogib_read(4)),(4,2,3));
        assert_eq!(ogib_start(4,0,0,1),0);
        assert_eq!(ogib_start(0,0,0,257),0);
        assert_eq!(ogib_act(2,1),0);
        assert_eq!(ogib_read(2),2);
        assert_eq!(ogib_start(0,u32::MAX,u32::MAX,1),1);
        assert_eq!((ogib_read(6),ogib_read(8),ogib_read(9)),(13,14,8));
        assert_eq!(ogib_act(3,21),1);
        assert_eq!((ogib_read(1),ogib_read(2)),(2,1));
        assert_eq!(ogib_start(2,0,0,0),1);
        assert_eq!((ogib_read(1),ogib_read(2),ogib_read(3)),(4,0,6));
    }
}
