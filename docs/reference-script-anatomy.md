# Reference script anatomy

What the owner's reference videos (suspension bridge, cargo ship, home solar system; transcripts and scene breakdowns supplied
2026-12-05) do from the first second to the last. New scripts follow this procedure; the writer prompt in `ladder_writer.py`
and the gates in `check_ladder` encode it. Analysis only; the transcripts stay with the owner.

## Beat sequence

1. **Hook:** "If you [do the simplest possible thing], you've got [the basic thing]." A coin sinks, a log spans a river, a panel
   lights a bulb. The first picture is that object.
2. **Rungs, one problem at a time:** *But* [a concrete problem], *So* [the fix], optional [everyday comparison], *That's the [NAME].*
   Each rung adds or changes one object on screen, and each NAME becomes an on-screen label.
3. **Everyday comparisons:** a straw in a milkshake, a sandcastle wall, squeezing toothpaste, a clothesline, a stepped-on garden hose,
   toy cars pushing a fridge. About one per rung or two, short, with no numbers.
4. **Real numbers and stories:** 27,000 wires per cable, 16 feet of movement, 200 tons of fuel a day, 3 miles to stop; a kite carrying
   the first rope at Niagara Falls; the Tacoma Narrows collapse. Numbers appear as on-screen chips tied to a source.
5. **Rhetorical turn, once or twice:** "Wait, how do you dig underwater? You don't. You make the water leave."
6. **Payoff:** a closing principle ("a bridge isn't standing on the river, it's hanging from two ropes tied to the ground"; "a ship this
   big doesn't float in spite of its size, it floats because of it"), sometimes a one-line tip.
7. **Callback question left open:** "So what's the simplest bridge you could build?" / "So why doesn't 200,000 tons of steel just sink?"
8. **Call to action:** "Follow us and send this to that friend who ..."
9. **Safety turn when it matters:** the solar video explains why the house goes dark in an outage and that the lineworker must stay safe.

Length follows the story: the references run about 2 to 3 minutes (roughly 350 to 450 spoken words, 8 to 12 rungs).

## Where the pipeline matches, and what is still different

| Reference | Pipeline today |
| --- | --- |
| Hook, But/So/That's the, payoff, callback, CTA | Same ladder format and gates |
| Everyday comparison per rung | Allowed: a short "Like ..." sentence with no figures needs no quote (it is a figure of speech, not a claim) |
| On-screen NAME labels | From "That's the X." tags |
| Number chips ("27,572 WIRES PER CABLE") | Only when a script supplies a sourced overlay; **not yet created automatically from claims** |
| 2 to 3 minute length | Depth limited by the pages fetched per topic (2 to 3), so free-model scripts run shorter, about 40 to 90 s |
| Stories (kite, Tubby) | Only if a fetched page contains them |

## Next

Auto-create sourced number chips from claims that contain a figure; fetch more pages per subject so rungs can run to 8 or more.
