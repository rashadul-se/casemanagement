"""Court procedure rules: stage order, allowed transitions, checklist per stage, fair-hearing guarantees."""
ORDER = ["filing", "hearing", "evidence", "ruling", "appeal", "closed"]
NEXT = {"filing": ["hearing"], "hearing": ["evidence", "ruling"], "evidence": ["ruling"], "ruling": ["appeal", "closed"], "appeal": ["closed"], "closed": []}
PRINCIPLE = {"filing": "Legality and notice (ICCPR Art.14)", "hearing": "Procedural justice (Tyler); child's voice (CRC Art.12)", "evidence": "Fair evidence; do no harm",
             "ruling": "Proportionality; best interests (CRC Art.3)", "appeal": "Right to independent review", "closed": "Reintegration and desistance (Maruna)"}
STEPS = {
 "filing": [("Identify the matter and parties", "Record the case code; confirm a guardian or advocate for any child."), ("Give written notice", "Plain language, in the person's own language."), ("Book interpreter and access support", "Qualified interpreter, never a relative.")],
 "hearing": [("Hold a private hearing", "Closed to media and public; trauma-informed setting."), ("Guardian or advocate present", "Mandatory for children; legal advice available."), ("Hear every side", "Speak, question evidence, call witnesses; protect child witnesses.")],
 "evidence": [("Collect and disclose evidence", "Standard: more likely than not. No coerced statements."), ("Protect sensitive records", "Treat S3-S4 material as restricted; share summaries only."), ("Check fitness to take part", "Joint review with the clinician if psychological level is 3-4.")],
 "ruling": [("Write a reasoned decision", "Facts, rule applied, principle, proportionality; best interests first."), ("Pick from the permitted menu", "Educative, then restorative, then supervised. Prohibited punishments are never used."), ("Give notice of appeal rights", "Appeal within 7-14 days to the independent body.")],
 "appeal": [("Independent review", "Reviewer not involved in the first decision."), ("Decide within 14 days", "Reasoned outcome; may reverse or vary.")],
 "closed": [("Record the outcome and seal", "Seal child records; conduct findings never enter the status file."), ("Schedule aftercare", "Check in at 3-6 months and plan relapse prevention.")]}
GUARANTEES = [("Written notice", "Allegation or claim stated in plain language."), ("Guardian or advocate", "Present for every child."), ("Interpreter and access support", "Provided free."),
              ("Private hearing", "No public or media attendance."), ("Reasoned written decision", "With appeal route stated."), ("No double punishment", "No retroactive rules.")]
