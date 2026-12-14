# Demo video script (3 minutes)

**Format:** Turkish voice-over with English subtitles. The "Narration" column below is the subtitle text; the
Turkish voice-over is in [`demo_script_tr.md`](demo_script_tr.md) and says the same thing. Record with demo mode on
(`?demo=1`), so the time control is visible.

Follows the six v1 user scenarios in order. Narration is short on purpose: let the screen
carry the content. Numbers below are what the screens show for the Docker setup on **simulation day 77**; check them
once before recording, and change the narration if a screen differs. Record with the UI in **English** (EN in the
top bar), so it matches the subtitles, the README screenshots and the English Power BI report; scene 6 switches to
Turkish once to show the language option.

## Before recording
1. `docker compose up -d` and open http://localhost:8080/?day=77 in Chrome, zoom 100 %, window 1920 × 1080.
2. Open Power BI Desktop with `powerbi/Nabiz.pbip`, refreshed, on page *Fleet Readiness*.
3. Close notifications (Windows: Focus assist / Do not disturb). Hide the bookmarks bar (Ctrl+Shift+B).
4. Recorder: OBS Studio (free) recording the whole screen, or Xbox Game Bar (Win+Alt+R, records one window only, so
   switching to Power BI needs a second clip). Edit and add captions in Clipchamp (built into Windows 11).
5. Do one dry run of the scenario in step 4: it takes about 6 seconds. Each run is saved to the database; delete the
   test scenarios afterwards if you want the Power BI table clean.
6. Speak slowly; 3 minutes is about 380 words. The narration below is about 340.

## Script

| Time | Screen and action | Narration |
|---|---|---|
| 0:00–0:15 | Fleet overview, day 77, no movement. The "Simulated data" badge is visible. | "This is NABIZ, a decision-support tool for aircraft engine maintenance. The fleet is simulated: the engines come from NASA's N-CMAPSS dataset, and the bases, aircraft and spare parts are generated. It answers three questions: how ready are we, what breaks next, and what should we do." |
| 0:15–0:45 | **Scenario 1.** Point at the base cards (fleet 94 %, 32 of 34 aircraft). Scroll to "3 engines need removal within 7 days, 4 within 30". Hover the interval bars, then the "Why" column. | "A maintenance planner starts here. Fleet readiness is 94 percent, above the 80 percent demand. Three engines need removal within a week. Each bar is a remaining-life interval, and decisions use its conservative end, because predicting failure too late is the expensive mistake. The 'why' column comes from SHAP: here, LPT outlet temperature is rising." |
| 0:45–1:15 | **Scenario 2.** Click engine ESN-35118. Show "4 to 44 days", Critical, the interval chart narrowing, the SHAP bars, the diagnosis "LPC + HPC". Pick a sensor in the trend selector. | "Clicking an engine shows its remaining life with uncertainty: four to forty-four days. The band narrows as the fault develops. The model explains the prediction in sensor terms, and a second model diagnoses the degrading module from sensors only: LPC and HPC, so the HPC and LPC kits are needed, and they are in stock." |
| 1:15–1:45 | **Scenario 3.** Maintenance plan. Show the bay timeline (ESN-35118 on day 78, Training bay 1). Toggle "Rule-based", then back. Scroll to "Does optimization pay off?". | "The planner gets a removal plan that respects hangar bays, spare engines and kits, recomputed every week. It can be compared with a simple rule-based plan. And honestly: under normal conditions the optimiser is not better than a well-designed rule, and the screen says so." |
| 1:45–2:00 | Press **+1 week** twice. The day counter and the overview change. | "Time can be moved forward: the whole fleet is simulated day by day, so the planner sees how risks develop." |
| 2:00–2:25 | **Scenario 4.** Scenario lab. Set flight tempo 1.3×, kit lead time 2×, click "Run 10 replications". Wait for the result: readiness falls 9.9 points to 88.5 %; recommended vs rule-based +4.0 ± 0.8 points. | "A fleet manager asks what if. Thirty percent more flying, and kits take twice as long. Ten simulated years run under both policies on the same random seeds. Readiness drops about ten points, and here the recommended policy wins by four points, because it orders kits for the predicted fault before the engine comes off." |
| 2:25–2:45 | **Scenario 5.** Power BI: *Fleet Readiness* (98.4 % card, weekly readiness by base, risk distribution), then *Scenario Comparison*. | "For weekly reporting, the same database feeds a Power BI report: readiness against demand by base, the risk distribution over the year, and every scenario compared, including the one we just ran." |
| 2:45–2:55 | **Scenario 6.** Chrome DevTools device mode (Ctrl+Shift+M, iPhone 12 Pro), overview and one engine. Tap **TR** in the top bar, then **EN** again. | "The operations screen also works on a phone, for the hangar floor, in English or Turkish." |
| 2:55–3:00 | GitHub repository page or the architecture diagram in the README. | "Python, SQL Server, FastAPI, React and Power BI, tested and running with one Docker command. Thanks for watching." |

## After recording
- Check that every number spoken matches the screen in the final cut.
- Put the video link in the README (section 1) and in the v1.0 release notes.
