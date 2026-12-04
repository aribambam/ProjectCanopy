"""What the UAT asks, shared by the printed pack (notebooks/uat_forms.py) and the online UAT page (scripts/uat_web).

Plain Python with no imports, so the online server can load it from the canopy venv. Each task has the observer's
wording (ask, ok, watch) and, for the online page, what the tester reads on their own (online) and the question
they answer in a box (answer), if any. {code} in the online text becomes the tester's code.
"""
TASKS = [
    dict(n="1", t="Find today's work", role="Underwriter", core=True,
         ask="You are a loan officer at the start of the planting season. How many farmers need your decision today? Open the first one.",
         ok="Says the number on the home card and opens the first farmer (Start, or the top of the To do list).",
         watch="Do they read the coloured groups (held back, declined, record incomplete)? Do they find Start?"),
    dict(n="2", t="Understand a decline", role="Underwriter", core=True,
         ask="Open a farmer that the score declined. In your own words, why was this farmer declined? Would you agree?",
         ok="Opens a farmer from the Declined group and gives a reason that matches the page, e.g. missed or weak "
            "seasons in the radar record, or the Top reasons on Step 2.",
         watch="Do they find Step 2 (Mobile analytics)? Do they use Top reasons, Quick checks or the season record?"),
    dict(n="3", t="Record a decision", role="Underwriter", core=True,
         ask="Make your decision on this farmer, write a short note, and finish.",
         ok="Chooses a decision, writes a note, presses Sign and finish and reaches the Decision recorded page. "
            "Asked for a name, they type their tester code (e.g. T1).",
         watch="Do they find the decision at the foot of Step 2? Do they expect choosing a row to save it?"),
    dict(n="4", t="Disagree with the score", role="Underwriter", core=True,
         ask="Find a farmer that the score approved. You have just heard their field flooded last month. "
             "Decline them and say why.",
         ok="Finds a score-approved farmer (All farmers tab, Approve filter), presses Override, chooses Decline, "
            "gives a reason and signs.",
         watch="Do they find All farmers and the filter? Do they understand Override?"),
    dict(n="5", t="Register a new applicant", role="Underwriter", core=True,
         ask="A farmer walks in to apply. Register them from the photo of their IC (card 01). Their phone number is "
             "012-345 6789 and their fields are near Kampung Sungai Dua, Kedah.",
         ok="+ New applicant, Scan IC fills in the name, age and address; they add the phone number and village and "
            "press Add applicant.",
         watch="Do they check the scanned details against the card? Do they find the village box?"),
    dict(n="6", t="Complete the application", role="Underwriter", core=True,
         ask="Outline the farmer's field, score them, add their phone record (phone sheet 01) and make a decision.",
         ok="Saves a field outline, presses Score and waits (about a minute), uploads the phone sheet on Step 2 and "
            "signs a decision.",
         watch="Is the outline tool understood? Do they wait for the score? Do they read the phone part (marked "
               "simulated)?"),
    dict(n="7", t="Follow up this season's loans", role="Monitoring officer", core=True,
         ask="Switch to the Monitoring officer view. Which loan needs a call first? You called: the farmer answered "
             "and says planting is two weeks late. Record the call and decide on the second payment.",
         ok="Options > Viewing as > Monitoring officer; opens the first loan (Start); chooses Reached and Hold or "
            "Release; adds the note; Save the call.",
         watch="Do they find the role switch in Options? Is \"hold tranche\" (the second payment) understood?"),
    dict(n="8", t="Check the bank's policy", role="Policy admin", core=True,
         ask="Switch to Policy admin. How many farmers does the bank decline now? How many would it decline if it "
             "also declined the Elevated group?",
         ok="Reads 29 now (Top 5%) and 57 for Elevated, from the home card or Options > Decline.",
         watch="Do they find the numbers without changing the policy? (If they change it, the reset puts it back.)"),
    dict(n="9", t="Ask for a second opinion", role="Underwriter", core=False,
         ask="Open a held-back farmer and ask for a second opinion. Does it change your view?",
         ok="Opens the second opinion on the decision sheet and says whether it helped.",
         watch="Only if the API key is set up. Do they read it as advice, not as the decision?"),
    dict(n="10", t="Check a plot before applying", role="Underwriter", core=False,
         ask="A farmer asks whether a field would qualify before applying. Use Check a new plot to draw it and read "
             "the result.",
         ok="Draws an outline in the plain and reads the result.",
         watch="Needs internet (Earth Engine). Is the drawing tool easy? Is the result understood?"),
    dict(n="11", t="Use it on a phone-sized screen", role="Underwriter", core=False,
         ask="(The window is narrowed to phone size.) Open any farmer and find where the decision is made.",
         ok="Opens a farmer and reaches the decision sheet on the narrow screen.",
         watch="Narrow the window by dragging its edge, or Chrome's device view (Cmd+Option+I, then Cmd+Shift+M)."),
]

UI = ["The screens are clear and easy to read.",
      "I could tell which farmers needed my attention first.",
      "The colours and labels made each farmer's status clear.",
      "I could move between pages without getting lost.",
      "The wording was plain and easy to understand."]
USE = ["I understood why the score approved, declined or held back a farmer.",
       "The satellite season record helped me judge a farmer.",
       "The phone data section (simulated) was easy to understand.",
       "Recording a decision with a note was straightforward.",
       "Registering a new applicant was straightforward.",
       "The monitoring view showed clearly which loans needed a call.",
       "I would trust this tool to support, not replace, an officer's decision.",
       "I would recommend this tool to an agricultural lender."]
FUNC = ["The dashboard worked without any error.",
        "I could reach every page I needed.",
        "My decisions and notes were saved and shown afterwards.",
        "Scan IC filled in the applicant's details correctly.",
        "The phone sheet upload read the file correctly.",
        "Scoring the new applicant gave a result.",
        "The dashboard worked on a phone-sized screen."]
COMMENTS = ["What did you like most?",
            "What would stop an Agrobank officer from using this?",
            "What should change first?"]
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
TESTERS = ["T1", "T2", "T3", "T4", "T5"]

# The online UAT page (scripts/uat_web): the tester reads this on their own, without an observer. props are files
# they download from the page; answer is a question they type the answer to.
ONLINE = {
    "1": dict(online="You are a loan officer at the start of the planting season. Find how many farmers need your "
                     "decision today, then open the first one.",
              answer="How many farmers need your decision today?"),
    "2": dict(online="Open a farmer that the score declined. Find out why they were declined.",
              answer="In your own words, why was this farmer declined? Would you agree?"),
    "3": dict(online="Make your decision on this farmer, write a short note, and finish. If you are asked for your "
                     "name, type your tester code, {code}."),
    "4": dict(online="Find a farmer that the score approved. You have just heard their field flooded last month. "
                     "Decline them and say why."),
    "5": dict(online="A farmer walks in to apply. Download the photo of their IC (below), then register them from it. "
                     "Their phone number is 012-345 6789 and their fields are near Kampung Sungai Dua, Kedah.",
              props=[("ic-card-01.jpg", "IC card photo")]),
    "6": dict(online="Finish this farmer's application: outline their field, score them (this takes about a minute), "
                     "add their phone record (download the phone sheet below) and make a decision.",
              props=[("phone-sheet-01.xlsx", "Phone sheet")]),
    "7": dict(online="Switch to the Monitoring officer view (in Options). Find the loan that needs a call first. "
                     "You call: the farmer answers and says planting is two weeks late. Record the call and decide "
                     "on the second payment.",
              answer="Which loan needed a call first?"),
    "8": dict(online="Switch to the Policy admin view. Find how many farmers the bank declines now, and how many it "
                     "would decline if it also declined the Elevated group. Please don't change the policy.",
              answer="How many now? How many with Elevated as well?"),
    "9": dict(online="Open a held-back farmer and ask for a second opinion.",
              answer="Did the second opinion change your view? Why?"),
    "10": dict(online="A farmer asks whether a field would qualify before applying. Use Check a new plot to draw a "
                      "field anywhere in the rice plain and read the result.",
               answer="What did the result tell you?"),
    "11": dict(online="Open the link you were sent on your phone (or make this window narrow). Open any farmer and "
                      "find where the decision is made."),
}
OUTCOMES = [("A", "Done, on my own"), ("H", "Done, but I needed help"), ("N", "I couldn't do it"), ("S", "Skipped")]

# Round 2 (from T3, 4 Dec 2026): the Monitor no longer records calls or holds the second payment (1 Dec: it watches the
# plot from the satellite only), so task 7 and the monitoring statement are reworded for these testers. T1 and T2 keep
# the round 1 wording above. The task number and statement position are unchanged, so results line up; read T3+'s task 7
# and use6 as the round 2 versions.
ROUND2 = ("T3", "T4", "T5")
ROUND2_TASKS = {
    "7": dict(ask="Switch to the Monitoring officer view. Which loan's plot is doing worst this season? Open it and "
                  "say what its This season chart shows. Then write a short case note.",
              ok="Options > Viewing as > Monitoring officer; opens the worst-ranked loan (ascending/descending arrow, "
                 "or the At risk filter); describes the chart (e.g. no planting flood yet, behind its district or its "
                 "past seasons); saves a case note.",
              watch="Do they find the order arrow or the filters? Do they understand the chart, or use How to read "
                    "this chart?",
              online="Switch to the Monitoring officer view (in Options). Find the loan whose plot is doing worst this "
                     "season and open it. Look at its This season chart (there is a guide to reading it if you need "
                     "one), then write a short case note.",
              answer="Which loan's plot was doing worst, and what did its chart show you?"),
}
ROUND2_USE = {5: "The monitoring view showed clearly which plots were doing badly this season."}
