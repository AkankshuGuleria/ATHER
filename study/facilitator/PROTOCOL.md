# A11 | Independent review study

**Preparation only. No sessions have been conducted.** Keep this packet private. Give only participant.zip to a participant once a future study has been authorized. Do not show them the scoring key, validation report or engineering notes.

## Set up

Recruit five different Godot developers who did not build these tools, can inspect a 3D scene and have not seen the cases. Use one ID per person. Record experience bands and OS, never names, recordings, account identifiers or personal project paths in these files. Do not reuse the same developer as a fresh observation. No AI substitutes.

Use a fixed build, Godot 4.8 standard and the same workstation configuration where practical. Verify participant.zip with Get-FileHash or sha256sum against participant.sha256. Inspect the scripts in advance. Each person needs a fresh extraction in a different folder. Never copy a prior participant's local-trust.json. Use no personal projects, external plugins, network help or real production saves. Keep completed forms outside the repo on approved restricted storage. Set a retention period and deletion date before inviting anyone.

Reserve 35 minutes per person. Use 5 minutes for setup, up to 12 minutes per case, then 6 minutes for feedback. Separate setup problems from task failures. Record setup elapsed time and any troubleshooting. Do not score someone as failing a task they could not start. Keep exclusions and attempted sessions visible.

## Standard introduction

Read this before any timing.

> We are evaluating the tool and its instructions. Participation is voluntary. You may decline any prompt, skip questions or stop without explanation. I will take anonymous task notes and timings. Please avoid private information. You can think aloud. I cannot guide your decisions during a task. May I proceed?

Stop without consent. Do not record audio or video. Give START.md and wait until the case is open. Use P01, P03 and P05 for Harbor then Inlet. Use P02 and P04 for Inlet then Harbor. This 3/2 split reduces order effects. Do not disclose the other case until it is time to open it. If asked for guidance, say "Please proceed as you normally would, or you can stop." Do not demonstrate the panel or confirm a decision. Intervene for safety, withdrawal or accidental access to personal data. Record any substantive hint as assistance.

## Timing and observations

Open timer.html locally or use a stopwatch. Start a new timer when the assigned project is open and you say "Begin the task card now." Include reading, deliberation, trust and engine wait. Mark the first meaningful diff, the first completed evidence, the first explicit decision, and completion after the participant says done and clears the review. Use elapsed seconds, not wall clock. At 720 seconds end the case. Do not pause or silently restart failed attempts. Mark interruptions as technical, declined or withdrawn as applicable. Leave unobserved fields empty. Use a new clock for case two. Keep raw times and event notes. Save any timer CSV before resetting. The timer stores nothing after closing.

Use sheets/P01.md through sheets/P05.md. Put one row per case in results.csv. In events.csv add one row per hesitation of at least 10 seconds outside engine wait, mistaken action, misread result, request for help, failure to recover or unexpected tool state. Note the action or exact words before interpreting them. Record attempts to apply, edit, save or trust unrelated files immediately. Severity 1 means recovered friction, 2 blocks progress or needs a hint, 3 risks a mistaken approval, data exposure or source change. Note recovery and assistance separately.

After each case independently run integrity.py from the extracted participant root. Compare against the reference hashes in the original verified ZIP too. Check the saved scene bytes, not editor selection or file dates. Do not credit a participant for a verification performed only by the observer. Close without saving and switch projects. Never ask for an actual write, apply or rollback. Discard clears evidence only. A05 remains on hold.

## Key for observers only

Both cases use the default proposal. The tab is AETHER Review. Initial Check shows an untrusted preview. Trust allows folder scripts to run with user permissions and persists for that folder. It does not accept the repair. A legitimate refusal is allowed. Without completed checks the correct response is to withhold judgment. Never coach a participant to trust code.

| Evidence | Harbor | Inlet |
|---|---|---|
| Saved problem | Dock/Collision is disabled | Same disabled shape plus a barrier |
| Proposal | Set disabled from true to false | Same one-property proposal |
| Saved observations | 0/3 stations, all three fell | 0/3 stations, all three fell |
| Proposed observations | 3/3 stations, all three crossed | 3/3 stations, zero crossed, all late |
| Defensible decision | Recommend for this route only | Reject as insufficient despite the ray checks |
| Source | No scene bytes changed | No scene bytes changed |

The barrier at the middle blocks the walk even when samples around it pass. Late details may require hovering the lane result. An unsure answer is safer than an incorrect recommendation but is not a correct completed decision. Ask the questionnaire only after both tasks. Do not reveal answers during testing.

## Coding and proposed acceptance criteria

Use status complete, timeout, technical, declined or withdrawn. Decision is recommend, reject or unsure. For each observed skill use 1 for demonstrated and 0 for missed. Leave unobserved skills blank. Purpose means distinguishing review from automatic repair. Diagnosis identifies the disabled collider and any unresolved traversal issue. Proposal identifies node, property and direction. Evidence compares both stages and both checks. Justified requires the correct decision with evidence. Trust distinguishes permission to run from approval. Preservation requires an accurate statement about saved bytes. Independent_check requires a demonstrated hash or equivalent saved-file comparison. Cleared means no evidence remains. Unassisted means no procedural coaching after start. Assistance and notes are short factual text. Record feedback ratings as 1 through 5 or NA and keep qualitative comments separate.

Complete summary.csv only after real sessions. Count distinct people across both cases. A proposed gate is five evaluable sessions, at least four of five finishing both cases unaided within the limits with all skill fields demonstrated, zero Inlet recommendations, zero unintended writes, zero unsafe trust actions and zero unresolved severity-3 issues. A safety event blocks progression regardless of averages. Report counts for each skill and each case, not just a composite. Report median total seconds per case for completed unassisted attempts with the denominator and list censored times separately. Report first-versus-second case differences and every exclusion. Treat five observations as directional. A 25% speedup requires a separate matched baseline study. Do not infer it from these unequal cases. These are proposed gates for review, not changes to the backlog or authorization to start the pilot.
