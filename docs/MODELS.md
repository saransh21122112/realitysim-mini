# Models, statistics and limitations

All results are **simulation frequencies under these assumptions**, not verified real-world probabilities.
No model has been calibrated against real operational data. Maps, orders and histories are synthetic unless
you upload demand history. Each scenario's full assumption list is also shown in the app.

## Shared method
- **Common random numbers.** Run *i* draws its whole random world from `(seed, stream, i)` before any strategy
  acts, and `simulate` is deterministic. Strategies and branches are compared on matched worlds. Batch size and
  worker count do not change results. Tuning uses a separate stream.
- **Success** = the run meets the user's constraints. **Critical failure** = a scenario-specific breach. They
  are not complements.
- **Intervals.** 95% Wilson for proportions, normal approximation for means. "Worst" is the worst sampled run,
  which tends to get more extreme as runs increase.
- **Stopping rule.** Check at 1,000, 10,000, then every 10,000 up to the maximum. For every monitored estimate
  of every strategy: half-width within tolerance (±0.01 absolute for probabilities, ±1% relative for means)
  **and** drift since the previous check within 0.01. The first check compares with the first half of the sample.
  Fewer than 1,000 runs is never certified.
- **Caveats.** Repeated checking makes nominal 95% coverage somewhat optimistic. Many estimates are checked with
  no multiple-comparison correction. "Converged" means precise and stable, not that the model is right.
  The top-two paired interval is also uncorrected and compares cost only.
- **Tuning.** Optuna (TPE) minimises mean cost including penalties over 60 worlds per trial. It can overfit that
  small sample, so a tuned setting can do worse than the default on fresh worlds.
- **Ranking.** Cheapest mean total cost among strategies meeting the success and failure limits (defaults 80% and
  5%); none qualifying means no winner. Pass/fail uses point estimates and flags intervals that straddle a limit.
  Success and failure are defined per scenario; where failure is just "not success", the failure limit becomes the
  stricter success requirement. Tuning still minimises mean cost and does not know about the limits.
- **Timed changes** apply from their time onward and never alter earlier history (tested per scenario).

## 3D layouts
Pieces (racks, queues, slots, crowds) draw recorded values only. Large quantities are scaled and the scale is
shown, so counting figures on screen gives a rounded value; the label has the exact one. Positions are schematic.
Crowd figures are not individuals: the outbreak model is well-mixed and has no spatial spread, so where a colour
appears means nothing. Delivery routing keeps its map instead.

## Scenarios
- **Routing.** SimPy vehicles, dock queues, three planners (nearest neighbour, deadline-first, Clarke-Wright).
  Travel = distance / speed x rush-hour curve x lognormal city, zone and road factors. Plans are fixed in the
  morning; rush orders are appended as new trips, not optimised into existing ones. A disabled vehicle finishes
  its current leg and its unfinished stops return to the queue. Idle vehicles wait
  while any other vehicle is still out, so stops handed back late can be picked up. Orders are still lost if the
  shift ends or no working vehicle is left. With tight deadlines, more traffic uncertainty
  does not always lower the on-time rate: extra spread also rescues some stops that would typically be late.
- **Warehouse.** Daily SimPy loop, lost sales, gamma lead times, hard storage cap. Picking is daily capacity with
  a backlog and does not constrain stock. Policies are given the true mean and variance (idealised).
- **Supply chain.** Two-state Markov supplier outages, regional shocks, material shortages, transport delays,
  order-up-to replenishment. A forced outage from the live controls lasts 14 days.
- **Fleet.** Weibull wear-out breakdowns, workshop bays, drivers, jobs that expire after two days. Time is
  working hours. Calendar and usage-based policies reset wear fully.
- **Demand.** Moving average, exponential smoothing, additive weekly Holt-Winters, each driving a periodic
  order-up-to policy. Holt-Winters here has no annual season. In the default data it has the lowest one-day error
  but can be **worse** than the simpler methods on the multi-step holdout because it extrapolates its trend.
- **Outbreak** (non-logistics, map-free sample). A toy stochastic SIR model, not calibrated, not medical guidance.
- **Support queue** (non-logistics sample). Mean wait is tested against Erlang C within 8%.

## The 3D view
Roads, stops, structures, vehicles, shipments, gauges and events come from the server's run of the model. City
buildings and the highway grid are decoration. The chamber shows **one** seeded run, not an average. Non-routing
scenarios use schematic layouts, so their distances and speeds are not meaningful and no km/h is shown.
Vehicles move in straight lines between stops, and a road's colour is the delay factor of vehicles on it.
