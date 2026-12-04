# QuantaTale reference videos: the signature

This is the standing style for all new QuantaTale output. It was derived from five reference videos supplied by the project owner (engine, bridge, cargo ship, solar panels, eyelid twitch). It extends `docs/video-direction.md`, which describes the first reference (the engine) and the machinery built for it.

**Method note.** Frames were extracted and inspected directly. Scripts were reconstructed from the burned-in captions with OCR, so wording is approximate. The audio was **not** reviewed (no speech model is reachable from the build environment), so voice, pacing and music are not specified here and the existing Kokoro voice stays until the owner says otherwise. The references set the *style*; their facts are not verified and must never be reused as sources. Every QuantaTale claim still needs the evidence rules in the project instructions.

## 1. What stays the same in every video (the signature)

1. **One continuous vertical take.** 720x1280, 30 fps, no cuts; the camera glides, pushes in, pulls back and orbits through one world. **Length follows the script**: the references happen to run about 110-180 s because their stories needed that long, but there is no minimum or maximum. A story with three rungs is a short video, one with thirty is a documentary.
2. **A build-it-up script** (section 3). Every idea is a problem that the next object or change solves.
3. **Captions** in the top third (about 15-25 % down): large light sans, white, centred, over a soft dark blur so they read on any background. One key word is bold, sometimes inside a thin blue selection box with small corner handles. Phrases reveal word by word. **Owner rule: at most five words on screen at a time, and no other text unless it is part of the video.**
4. **Label tags** name a thing the moment the narration names it: a rounded, bold, all-caps tag in the lower third (about 70 % down), tilted a couple of degrees, with a dark outline and soft shadow. Colour carries meaning: yellow for a named part (`THE COFFERDAM`), light blue for a quantity (`20,000 CONTAINERS`), white for a state (`EMPTY`), and an icon tag for a device such as `REWIND`.
5. **Number chips** for one sourced figure: a dark pill with a big number and a small unit (`15 blinks / min`, `27,572 wires per cable`, `8x heavier than water`).
6. **Show the invisible.** Cutaways (underwater, underground, inside a part), dots flowing along a path for current, signals or water, glows for events, and an inset circle that zooms into a cross-section for scale.
7. **Small human figures** where scale or stakes help (a worker on a pole, a rower beside a hull). They are simple and friendly, never comic when the subject is serious.
8. **Callback ending**: the last beat returns to the opening image, then one spoken, personal call to action (for example, send this to the friend whose eye has been twitching all week).

**Overlays remain topic-dependent.** Tags, chips and insets appear only when the narration gives the viewer something to read off. A topic with none is fine (the owner's standing rule).

## 2. What changes per topic: the world

The signature is the method, not one room. Each video builds **one world suited to its subject** and stays in it:

| Video | World | Notes |
|---|---|---|
| Engine | Warm low-poly workshop | Cut-open cylinder, sparks, belt of flowing dots (built; `factflow.workshop`) |
| Bridge | Low-poly river valley | Layered earth and see-through water, cranes, barge, ship, trees |
| Cargo ship | Toy harbour with an underwater cutaway | Cranes, containers, small figures, waterline |
| Solar | Soft-shaded rooftop and street, dusk for the grid | Wire drawn as a string of lights; circuit-board close-up; phone at the end |
| Eyelid | Realistic illustrated macro (skin, muscle fibres, nerve threads) | Dark red muscle world, glowing signals, everyday vignettes (phone, alarm clock, car) |

Rule of thumb: pick the world from what the viewer must see (inside, underwater, microscopic, a street) and keep one world per video. A new world is a new entry in the world menu, not a new pipeline.

## 3. The script formula ("the ladder")

All five scripts follow the same shape, in plain second person, short sentences, spoken numbers:

1. **Hook** (one sentence, an everyday picture): "If you drop a log across a river, you've got a bridge." / "Drop a coin in the middle of the ocean, and it sinks." / a question about the viewer's own body.
2. **Rung 1: a limit.** "But make it longer, and it snaps in the middle."
3. **Rung 1: the fix**, as an action you perform: "So you stand a post in the river." An object appears or changes.
4. **Name it after showing it.** "That's the cofferdam." The tag appears here.
5. **Repeat as many rungs as the story needs** (the references use about 6-12, but that is an outcome, not a rule), each *But* (problem) then *So you* (fix). Vary with a rhetorical question and a blunt answer ("Wait, how do you dig underwater? You don't. So you make the water leave."), an analogy ("squeezing toothpaste underwater"), one number with a chip, and now and then a flashback (`REWIND`) to replay a failed idea.
6. **Payoff and callback**: put the pieces together and return to the opening image.
7. **Close with one call to action**, personal and specific.
8. **Responsibility line when the topic touches health or safety**: say when to see a doctor or call a professional, as the eyelid video does ("if it spreads to your cheek or forces your eye shut, go see a doctor").

Outlines of the references:

- **Bridge**: log snaps, so posts; mud sinks posts, so dig to rock; cannot dig underwater, so build a ring of steel walls and pump the water out (*the cofferdam*), pour concrete through a pump pipe; but posts block ships, so keep two giant towers; nothing holds the road, so hang it from cables (*suspension bridge*); cables yank the towers, so bury concrete anchors; how do you get the first rope across (Niagara Falls, 1848); a cable is thousands of wires; the deck needs metal expansion teeth.
- **Cargo ship**: a coin sinks, a house-sized block sinks harder; so bend the steel into a bowl of air (*the hull*), water pushes back up; more cargo sinks it, so mark a limit (*the Plimsoll line*); empty it tips, so fill the bottom with seawater (*ballast*); one hole sinks it, so split the hull into rooms (*steel doors*); a floating box goes nowhere, so add a propeller; stack 20,000 containers.
- **Solar panels**: one panel lights one bulb; more panels need wiring, so plug them in a row (*series*); flat panels collect dust and miss the sun, so tilt them south (*racking*); panels make direct current, houses use alternating, so convert it (*the inverter*); one shaded panel kills the row, so add *bypass diodes*; in a blackout the inverter shuts off to protect line workers, so the fix is a battery; send this to a friend with panels.
- **Eyelid**: you never told it to move, yet it twitches; a ring of muscle made of thousands of threads, each bundle with its own wire to the brain; one wire fires on its own; causes in a short list (caffeine, stress, bad sleep, screens); the funny part is that nobody else can see it; usually gone in days or weeks; see a doctor if it spreads or shuts the eye.

## 4. What this means for the system

Gaps between this direction and what exists, in the order they should be closed (each its own small PR):

1. **Script stage (Stage 6).** A structured ladder script (hook, rungs of problem and fix, names, numbers, callback, call to action) plus a linter for it. The beats schema already has the roles (`problem`, `solution`); a *But* maps to a problem, a *So you* to a solution, and a *That's the* to a label tag.
2. **Label tags and number chips** in the reference look (colour meaning, tilt, pop-in, icon tags), as new overlay kinds.
3. **Caption v3**: soft dark blur behind the text, word-by-word reveal, selection box with corner handles. Still five words maximum. *(Done.)*
4. **A world menu.** *(started)* The workshop room is now one world among several, chosen by `world` in the spec (default `workshop`, so existing specs are unchanged). `valley` is the first addition: a low-poly river valley drawn as a diorama slab with a layered cutaway (topsoil, clay, rock, riverbed) and translucent water, for bridges, dams, tunnels and foundations. Each world declares its opening shot and camera limits in `workshop_worlds.py`; unknown names are refused. `harbour` adds a quay and open sea cut away to show the water column and seabed, for ships, buoyancy and anything floating. `street` is a city block cut away at the front to show the road layers, with pavements, buildings and lamps, for roads, traffic, lights, pipes and anything in a town. `rooftop` is the top of a building cut away to its roof layers and floors, set against a skyline, for rain and drains, tanks, antennas, solar panels, wind and heat. `macro` is a dark, smooth-shaded, realistic illustrated close-up cut through skin, fat and muscle fibres with glowing nerve threads and a blood vessel, for the body, senses, pain and anything too small or deep to see. All four reference worlds are now on the menu.
5. **Rendering any length.** The fixed 8-90 s limits are gone (length is decided by the script); what remains is a configurable frame rate (the references use 30 fps) and rendering long videos in segments (matrix jobs, then concatenate) so one GitHub Actions job never has to hold a whole documentary.
6. **Re-do the pilot** with the ladder script and the new overlays, then review.
7. **Switch the default** (`choose_visual_style`) once a human has approved a pilot.

## 5. Sensitive topics (decision needed)

`docs/video-direction.md` currently keeps health, disease, disasters, war, nuclear and injury topics on the holographic profile. The eyelid reference is a health topic made in this style: realistic illustration, no toys, no comic props, and a doctor line. **Proposed change:** replace "sensitive topic means holographic" with a tone rule, namely that sensitive topics use the realistic macro world, no comic figures or toy props, and always carry the responsibility line. Abstract topics and other worlds (Mars, the Moon) keep the holographic profile. This is not applied in code until the owner confirms.
