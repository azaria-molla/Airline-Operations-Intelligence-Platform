# How These Industry Precedents Actually Worked — and What They Mean for Ethiopian Airlines EAG-02

## TL;DR

The three examples in the KAMA brief are best understood as **evidence that airlines can detect operational problems earlier, combine fragmented operational data, and use decision-support tools to reduce disruption**. They are **not benchmarks for Ethiopian Airlines**, and they are not three implementations of the same product.

The Lufthansa/SWISS example is particularly important to correct. The original 2022 source does **not** say that SWISS made an airport-capacity forecast “40% more accurate.” It says a machine-learning model predicted a disruptive Swiss wind phenomenon called *Bise* with a **40% relative improvement over Lufthansa's existing rule-based method at a two-hour forecast horizon**. Bise can reduce Zurich Airport arrival capacity by up to 30%, so better wind prediction helps operations teams anticipate the resulting capacity problem. citeturn413892view0turn409421search1

That experiment sat inside a much larger Lufthansa/SWISS program called the **Operations Decision Support Suite, or OPSD**. A newly published 2026 technical paper shows that OPSD now brings aircraft, passenger, crew and other operational information together and helps controllers recover schedules after disruption. The system remains human-controlled: it proposes changes; operations staff review and implement them. citeturn209410view0turn397734view0

American Airlines' **HEAT** tool addresses a different problem. When severe weather reduces how many flights a hub can handle, HEAT evaluates weather, flight loads, passenger connections, gates, air-traffic-control restrictions and crew constraints, then coordinates changes to arrival and departure times. American reported in 2023 that this had prevented nearly 1,000 cancellations since its 2022 launch. The number is airline-reported and American has not publicly disclosed a rigorous calculation method for the counterfactual—what exactly would have happened without HEAT. citeturn413892view2turn930842search0

The EUROCONTROL figure is different again. **46% is not an improvement achieved by anyone.** In EUROCONTROL's 2024 data, 46% of delay minutes were classified as “reactionary,” meaning delay carried forward from earlier operational problems. That equated to about 8.0 minutes per flight. The statistic is therefore evidence that propagation is a very large part of airline delay, which supports the business case for EAG-02. citeturn413892view3turn160742view2

For Ethiopian Airlines, the most transferable lesson is **not “copy HEAT” or “copy Lufthansa.”** It is to build a much narrower first product: read the airline's existing operational signals together, identify which current disruption is likely to affect which later flights, explain the dependency, and warn controllers early enough for them to act. That is closely aligned with the KAMA brief's requested historical testing followed by read-only shadow operation, with humans retaining all decisions. [KAMA EAG-02 brief](sandbox:/mnt/data/a-disruption-seen-before-it-spreads.pdf)

## What the KAMA precedents actually represent

The three precedents sit at different points in the disruption-management process.

| Precedent | Actual problem addressed | What the system did | Reported evidence | Relationship to EAG-02 |
|---|---|---|---|---|
| Lufthansa / SWISS Bise forecasting | Anticipate weather that reduces Zurich airport capacity | Predicted a disruptive wind event hours ahead | 40% relative improvement over existing forecasting rules at two hours | **Early warning precedent** |
| Lufthansa / SWISS OPSD | Recover aircraft, passengers and crews after disruptions | Brings operational data together and proposes recovery scenarios | Daily operational use; measured cost and CO₂ savings | **Decision-support and data-integration precedent** |
| American Airlines HEAT | Keep a large hub moving during severe weather | Coordinates flight timing around reduced hub capacity | Nearly 1,000 cancellations reportedly prevented by 2023 | **Hub disruption-management precedent** |
| EUROCONTROL | Measure why European flights are delayed | Categorizes delay causes across participating airlines | 46% of delay minutes in 2024 were reactionary | **Evidence that disruption propagation matters** |

The important distinction is that EAG-02 is asking for an **early-warning advisory system**, whereas Lufthansa's mature OPSD and American's HEAT go further into recommending or coordinating operational changes. EUROCONTROL is not a system at all; it is measurement evidence. citeturn413892view0turn413892view2turn413892view3turn209410view0

## Lufthansa and SWISS: what actually happened

### The “40% more accurate” claim

Zurich Airport can be affected by a north-easterly wind known as *Bise*. When it becomes sufficiently strong, runway configurations and intersecting arrival/departure paths can reduce airport capacity substantially. Google and Lufthansa therefore tested whether the Bise could be predicted earlier and more reliably. citeturn409421search0turn409421search1

They used roughly five years of MeteoSwiss weather data from multiple stations across Switzerland. Inputs included wind direction and speed, pressure, temperature, humidity, station altitude and related measurements, generally at ten-minute intervals. The team cleaned the data, dealt with missing values and transformed the measurements into a form suitable for forecasting. citeturn413892view0

There was an important difficulty: Bise events were relatively rare, so the training data contained many more “normal” periods than Bise periods. The project therefore gave extra weight to examples in and around Bise events so the system would not simply learn to predict “no Bise” most of the time. citeturn413892view0

The model was evaluated against Lufthansa's existing rules-based forecasting approach. At the **two-hour forecast horizon**, Google reports a **40% relative improvement**. The evaluation used measures combining how many true Bise events were detected and how many false warnings were avoided. In simple terms, the model became better at **catching the event without crying wolf too often**. citeturn413892view0

This is why the KAMA wording needs care. The source does not demonstrate “40% better capacity forecasting” directly. It demonstrates **better prediction of a weather condition that can cause a capacity reduction**. Lufthansa's operations team can then translate that warning into anticipated operational consequences. citeturn413892view0turn409421search1

### The larger OPSD system matters more for Ethiopian Airlines

The weather experiment was part of a broader Lufthansa Group and Google collaboration begun in 2019. SWISS became the first Lufthansa Group airline to deploy the resulting **Operations Decision Support Suite**. Its purpose was to overcome a common airline problem: crew data lived in one system, aircraft and maintenance information in others, passenger information elsewhere, while controllers had to mentally combine them under severe time pressure. citeturn409421search4turn413892view1turn209410view0

OPSD created a common operational data layer rather than replacing every existing airline system. Updates from different source systems were translated into a common format. The platform could therefore reason about aircraft, crew, passenger connections, maintenance and the schedule together. citeturn209410view0

This architecture produced an unusually useful lesson for EAG-02: **the hard part was not primarily the algorithm**. The 2026 paper says roughly 20 developers worked over four years on preparing data and user interfaces, compared with five people building the optimization engines. That strongly suggests that clean operational relationships and reliable data feeds are likely to matter more to an Ethiopian Airlines pilot than selecting a sophisticated AI model on day one. citeturn209410view0

When a disruption occurs, OPSD can examine possible combinations of aircraft assignments, passenger journeys and crew availability. It needs to respect constraints such as aircraft location, turnaround time, maintenance, passenger connection time, seat availability, crew location, crew qualifications, legal work limits and required rest. It then proposes workable recovery scenarios. citeturn209410view0

Crucially, **people still decide**. Earlier SWISS documentation describes operations controllers reviewing the proposed scenario before executing it. The mature system therefore uses automation to reduce the number of possibilities humans must manually investigate rather than replacing operational control. citeturn413892view1turn409421search2

The 2026 paper reports that the SWISS schedule optimizer was used on 1,038 days between January 2022 and January 2025 and that controllers accepted more than 222,000 system-suggested changes. It also reports directly attributable operating-cost savings from the schedule optimizer. The authors explicitly acknowledge that some wider resilience benefits are difficult to measure and rely partly on controller feedback. citeturn397734view0

That distinction is valuable: **measurable savings, operational usefulness and predictive accuracy are different things**, and they should not be collapsed into one KPI.

## American Airlines HEAT: managing a hub before weather overwhelms it

American Airlines developed HEAT—the **Hub Efficiency Analytics Tool**—internally and launched it in April 2022. Its focus is severe-weather disruption at major hubs rather than predicting general knock-on delay across an airline network. citeturn413892view2turn930842search0

A major hub normally operates with waves of inbound and outbound flights. Severe weather may suddenly reduce the number of aircraft that can safely arrive, depart or move around the airport. If the airline continues trying to operate the original schedule, aircraft, gates, passengers and crews can accumulate at the hub faster than the airport can process them. That can eventually force large numbers of cancellations. HEAT's purpose is to reshape the operation before it reaches that point. citeturn413892view2turn930842search6

American says HEAT considers:

- weather and the expected operating capacity of the hub;
- how full individual flights are;
- passenger connections;
- available gates;
- air-traffic-control restrictions; and
- crew constraints. citeturn413892view2

It then evaluates the flights together rather than handling each delayed flight independently and proposes coordinated changes to arrival and departure timing. Operations personnel in American's Integrated Operations Center use the output as part of their irregular-operations process. citeturn413892view2turn611278search6

This is a key similarity with the Lufthansa case: **the useful unit of analysis is not one flight in isolation.** A decision concerning one flight changes aircraft availability, crew location, gates and passenger connections elsewhere. Both systems therefore consider relationships between operational resources. citeturn413892view2turn209410view0

American's July 2023 announcement reported that HEAT had prevented nearly 1,000 cancellations since its initial deployment. American's 2024 investor material subsequently reported more than 1,000 and explicitly labeled the source as **internal data**. citeturn413892view2turn930842search0

There is some external support for the seriousness of the work: HEAT became a finalist for the 2024 INFORMS Franz Edelman Award, whose selection process includes independent practitioners and academics reviewing and verifying entrant claims with the project team and users. INFORMS describes HEAT as using optimization and AI techniques and says it had been used more than 100 times at major hubs by that stage. citeturn611278search0turn611278search1

However, an important limitation remains. Neither American nor INFORMS publicly provides enough detail to reproduce the **“cancellations prevented” calculation**. We do not know precisely how American constructed the no-HEAT counterfactual, how similar comparison weather events were selected, or the confidence interval around the estimate. The number should therefore remain labeled **airline-reported**, exactly as KAMA does. American later described comparisons with similar non-HEAT weather events, but that still does not constitute a fully published evaluation method. citeturn561839search3turn930842search0

For EAG-02, HEAT is therefore more valuable as evidence about **operational design**—combine many constraints, coordinate decisions at hub level, and keep a human operations center in control—than as a numerical performance target.

## EUROCONTROL: what “46% knock-on delay” actually measures

EUROCONTROL's Central Office for Delay Analysis, or CODA, collects detailed airline delay information and classifies delays using industry delay codes. In its 2024 annual analysis, reactionary delay accounted for **46% of delay minutes**, equivalent to approximately **8.0 minutes per flight**, and was the largest delay category. citeturn413892view3turn160742view2

The underlying dataset was not every flight in Europe. EUROCONTROL states that its CODA sample represented **60.9% of commercial flights in the ECAC region in 2024**. This is a large sample, but the 46% should therefore be interpreted as a measurement from participating airline data rather than a literal census of all European flights. citeturn160742view2

EUROCONTROL's definition of reactionary delay is also broader than the shortened wording in the KAMA brief. Its reactionary categories include:

- waiting for connecting load;
- passenger/check-in connection problems;
- late arrival of the aircraft from its previous flight;
- late arrival of cabin crew;
- late arrival of flight crew; and
- operations-control consequences such as rerouting, diversion, consolidation or aircraft changes. citeturn160742view1turn229191view2

So the KAMA phrase describing knock-on delay as a flight being late because “its aircraft or crew arrived late” captures two major mechanisms, but **not the complete EUROCONTROL category**.

EUROCONTROL also explains why propagation occurs structurally. Aircraft and crews typically operate sequences of flights. If one sector finishes late, the next sector may begin with less than its required turnaround or connection time. Passengers and baggage may also arrive late from connecting flights. The initial problem therefore consumes whatever buffer existed in the schedule and transfers delay into later flights. citeturn229191view1turn160742view2

This statistic is highly relevant to Ethiopian Airlines because it demonstrates why merely identifying the **original cause** of a delay is insufficient. The operational value is in understanding **where that delay can travel next**.

## What should transfer to Ethiopian Airlines — and what should not

The KAMA challenge asks something narrower than either mature Lufthansa OPSD or American HEAT: **“How can the operations team see a disruption coming, early enough to protect the connections?”** It provides two years of operations and delay records, read access to selected systems and an operations-centre counterpart. It calls for historical testing first and then operation alongside live work without changing live decisions. [KAMA EAG-02 brief](sandbox:/mnt/data/a-disruption-seen-before-it-spreads.pdf)

That makes the most sensible pilot an **early-warning layer**, not a full recovery optimizer.

### What the pilot should learn from these precedents

First, **join the signals before trying to build an advanced model**. Lufthansa's experience strongly suggests that the foundation is a consistent picture of which aircraft, crew and passengers depend on which flights. citeturn209410view0

For Ethiopian Airlines, a useful representation would be:

**Flight ET-A arrives → aircraft continues as ET-B → some crew continue on ET-C → connecting passengers transfer to ET-D and ET-E.**

If ET-A is now predicted to be 35 minutes late, the system should immediately calculate which downstream dependencies lose their available buffer.

Second, the system should predict **propagation**, not simply delay. EUROCONTROL shows why this matters: a large share of total delay is inherited from something that happened earlier. citeturn413892view3

An alert should therefore look conceptually like:

> ETxxx is currently at risk of arriving 27–35 minutes late. The aircraft is scheduled to operate ETyyy 52 minutes later. Normal turnaround requires approximately 45 minutes, leaving only 7 minutes of remaining buffer. ETyyy therefore has a high risk of knock-on delay. Twelve connecting passengers and one onward crew dependency are also exposed.

That example is a **proposed Ethiopian Airlines design**, not something documented as being used by Lufthansa or American.

Third, prediction should have **several warning horizons** rather than a single yes/no answer. The Lufthansa Bise experiment is useful here because performance was explicitly tested as the forecast horizon became longer. A warning two hours early may be less certain than one 30 minutes early, but it can be much more operationally useful. citeturn413892view0

Fourth, the tool should explain **why** it thinks disruption will spread. That explanation might be aircraft rotation, crew rotation, minimum turnaround, passenger connection exposure, weather or a combination. This fits KAMA's requirement for an “explained warning” and follows the broader lesson from both OPSD and HEAT that operational decisions depend on multiple interacting constraints. citeturn413892view2turn209410view0

Fifth, **humans should remain firmly in control**. That is not merely a restriction imposed by the KAMA pilot. It is consistent with both major airline precedents: SWISS controllers review proposed OPSD scenarios, while American's IOC activates and uses HEAT during disruptions. citeturn413892view1turn413892view2

## How I would frame the EAG-02 pilot

The first four weeks in Addis Ababa should concentrate mainly on understanding how disruption actually propagates inside Ethiopian Airlines rather than immediately training a large AI model. The objective should be to map how aircraft, crew, passenger connections, turnaround processes and existing control-room decisions interact.

Using the two years of historical records specified in the brief, the pilot can then reconstruct previous disruptions minute by minute. For each point in time, it asks: **given only the information that was available then, could we have warned the controller that this disruption would later reach another flight?** That avoids accidentally allowing the system to “see the future” during testing.

The historical phase should directly produce the measures KAMA asks for:

**Warning lead time:** how long before the downstream disruption became obvious did the alert appear?

**Alert accuracy:** of the flights the system warned about, how many actually became disrupted?

**Disruption coverage:** of the real downstream disruptions in the records, how many did the system catch?

**Knock-on share:** what proportion of Ethiopian Airlines' actual delay minutes appears to be reactionary under an agreed definition?

**Operator usefulness:** when operations staff review the alerts, which would genuinely have helped them act?

Those should be treated as **pilot measurements of Ethiopian Airlines' own operation**, not targets copied from Lufthansa, American or Europe.

Only after that historical testing should the same system run alongside live operations in **shadow mode**. It would continuously produce warnings and explanations, but controllers would operate exactly as they do today. The pilot could then compare what the system said at 120, 60 and 30 minutes before a disruption with what actually occurred.

The strongest initial product may therefore be much simpler than the systems described in this research:

**Existing airline data → dependency map → risk of propagation → explanation → controller alert.**

Recovery optimization—suggesting aircraft swaps, retiming flights, changing crews or rerouting passengers—could become a later product if Ethiopian Airlines wants it. Attempting that within the initial EAG-02 pilot would substantially expand the scope beyond the challenge brief and into the much harder territory occupied by OPSD and HEAT.

## Evidence limits and the main research conclusion

The evidence is uneven, and that matters.

The Lufthansa/SWISS Bise case is technically well documented by Google, but the famous **40% figure applies to prediction quality for the Bise weather event, not directly to airport capacity or network delay reduction**. Treating it as a “40% more accurate capacity forecast” overstates what the experiment actually demonstrated. citeturn413892view0

The broader Lufthansa/SWISS story is now much stronger because a peer-reviewed 2026 paper documents OPSD's architecture, operational workflow, adoption and measurement approach. I have used that newer paper as an **update to the 2022 precedent cited by KAMA**, rather than pretending the later results existed when the original claim was published. citeturn209410view0turn397734view0

American provides good public information on HEAT's inputs, workflow and use by its Integrated Operations Center. Its cancellation figure is backed by internal company data and the project received external scrutiny through the INFORMS Edelman process, but the exact mathematical method for determining that a particular cancellation was “prevented” remains unpublished. citeturn930842search0turn611278search0

EUROCONTROL provides the strongest independently documented evidence in the brief, but its 46% figure is **descriptive evidence about the scale of propagated delay**, not proof that a particular technology reduced it. The measurement is based on a large but incomplete sample of European commercial flights and on standardized delay classifications. citeturn160742view2turn229191view2

Taken together, the precedents support a clear direction for EAG-02: **the opportunity is not merely to predict whether individual Ethiopian Airlines flights will be late. It is to detect an emerging problem, understand the operational relationships attached to it, and show the operations center which later flights are likely to be affected while there is still time to intervene.**

That is narrower than Lufthansa OPSD and American HEAT, but it is also much more realistic for KAMA's four-week immersion and twelve-week pilot—and it directly tests the central hypothesis behind the challenge rather than chasing another airline's reported result.