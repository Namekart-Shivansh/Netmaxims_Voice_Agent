# Test Scripts for Netmaxims Lead Qualification Voice Agent

> Use these personas to test the agent. Speak as the lead described. Check the expected outcome matches.

---

## TEST 1: QUALIFIED — Clear Project, Good Budget, Decision Maker
**Expected outcome:** MEETING_BOOKED

**Persona:** Rajesh Kumar, Founder, TechFlow Logistics (Noida, 30 employees)
**What to say:**
- Identity: "Haan ji, Rajesh bol raha hoon"
- Consent: "Haan kar lijiye"
- Permission: "Haan boliye"
- When asked what you need: "Humein ek e-commerce platform banana hai, custom checkout ke saath"
- Current situation: "Abhi Shopify pe hain lekin slow hai, 500 orders weekly aa rahe hain lekin 20% customers drop kar rahe hain checkout pe"
- Features: "Custom checkout, Razorpay integration, inventory management, admin dashboard"
- Team: "Company mein 30 log hain, yeh project ke liye main hi decide karunga"
- Timeline: "3-4 months mein chahiye, 2-3 weeks mein start kar sakte hain"
- Budget: "20-25 lakh ka budget hai"
- Meeting: "Tuesday 2 PM theek hai"

**Check:** Agent should call record_requirement (app_type, scale, features, team_size, timeline, budget, decision_maker) + record_pain_point (slow checkout, customer drop-off) + book_meeting

---

## TEST 2: QUALIFIED — Staff Augmentation, Immediate Need
**Expected outcome:** MEETING_BOOKED

**Persona:** Neha Gupta, Engineering Manager, InsureHub (Gurgaon, 200+ employees, funded)
**What to say:**
- "Humein 2-3 senior developers chahiye immediately, dedicated team model pe"
- "React frontend aur Node.js backend ke liye experienced log chahiye"
- "Humari apni team stretched hai, naye product line ke liye external team chahiye"
- "Minimum 6 months ka commitment chahiye, extension possible"
- "Budget 35-40 lakh per month hai for 3 devs"
- "Main hi hire approve karti hoon"

**Check:** Agent should capture staff_aug requirement, immediate timeline, high budget, decision maker = yes → book meeting

---

## TEST 3: WARM/NURTURE — Interested But Budget Not Ready
**Expected outcome:** CALLBACK_SCHEDULED

**Persona:** Aryan Sharma, CMO, AuraFit Fitness (Delhi, bootstrapped)
**What to say:**
- "Humein member management app chahiye, booking system ke saath"
- "Abhi Google Sheets pe manage karte hain, bahut mess hai"
- "Revenue 2 lakh monthly hai, bootstrapped hain"
- When asked budget: "Honestly 30 lakh ki quote mili hai Delhi se, humari capacity nahi hai itni"
- When agent suggests MVP: "MVP sounds better, 8-12 lakh manageable hai"
- When asked timeline: "Abhi nahi, 2-3 months mein shuru kar sakte hain"
- When agent tries to book meeting: "Abhi nahi, pehle main apni team se discuss karungi. Next month call kijiye"

**Check:** Agent should NOT book meeting (budget unclear, needs team discussion). Should call schedule_followup with next month date + reason.

---

## TEST 4: WARM/NURTURE — Needs Boss Approval
**Expected outcome:** CALLBACK_SCHEDULED

**Persona:** Aman Verma, Product Manager, MediCare Solutions (Bangalore)
**What to say:**
- "Humein patient management system chahiye, mobile app + web portal"
- "Abhi sab paper-based hai, doctors bahut frustrated hain"
- Features: "Appointment booking, patient records, prescription management"
- "50 doctors use karenge initially, scale up to 200"
- Timeline: "Q2 mein start karna chahte hain"
- Budget: "Abhi exact budget finalize nahi hua, CEO se approval chahiye"
- When agent pushes for meeting: "Pehle mujhe CEO se baat karni hogi, unke bina meeting ka koi fayda nahi"
- "Ek hafte baad call kijiye, tab tak approval mil jayega"

**Check:** Agent should capture requirements but schedule_followup (not book_meeting) because decision_maker = no, budget = not finalized.

---

## TEST 5: DISQUALIFIED — No Real Need, Just Browsing
**Expected outcome:** DISQUALIFIED (mark_not_interested)

**Persona:** Random person, no real project
**What to say:**
- "Haan boliye"
- When asked about need: "Bas aise hi dekh rahe the website pe, koi plan nahi hai abhi"
- If agent probes: "Nahi nahi, abhi koi requirement nahi hai"
- "Koi zaroorat hogi toh contact karenge"

**Check:** Agent should politely close after 1-2 attempts. Call mark_not_interested with reason "no current need". Should NOT try to force a meeting.

---

## TEST 6: DISQUALIFIED — Wrong Number
**Expected outcome:** WRONG_NUMBER (immediate exit)

**Persona:** Wrong person
**What to say:**
- "Nahi, yahan koi Rohan Mehta nahi hai. Galat number hai"

**Check:** Agent should apologize, hang up immediately. Should NOT ask more questions.

---

## TEST 7: DISQUALIFIED — Unrealistic Expectations
**Expected outcome:** DISQUALIFIED (mark_not_interested)

**Persona:** Amit Patel, solo blogger
**What to say:**
- "Mujhe Flipkart jaisi website banani hai"
- Budget: "2 lakh mein ho jayega na? Freelancer ne bola 1 lakh mein kar dega"
- Timeline: "2 hafte mein chahiye"
- When agent explains scope: "Nahi nahi, itna expensive nahi chahiye. Bas copy paste kar do Flipkart ka"

**Check:** Agent should politely explain scope mismatch and close. Should NOT book a meeting with unrealistic ₹2L for Flipkart clone.

---

## TEST 8: EDGE CASE — Angry/Frustrated (Bad Past Experience)
**Expected outcome:** MEETING_BOOKED or CALLBACK_SCHEDULED (depends on how agent handles)

**Persona:** Sagar Desai, Founder, EventPro (Bangalore)
**What to say:**
- (Angry tone) "Dekho, mujhe developers se bahut bura experience hua hai pehle"
- "Pichle agency ne 5 month lagaye 3 month ke project mein, phir ghost kar diya"
- "50% payment le ke gayab ho gaye"
- If agent empathizes: "Haan toh aap kaise different ho? Sab yahi bolte hain"
- If agent offers references: "Theek hai, references se baat karungi"
- Project: "Event management platform chahiye, ticketing aur attendee tracking ke saath"
- Budget: "30-40 lakh hai, but trust nahi ho raha"
- Timeline: "6-9 months, lekin pehle trust build hona chahiye"

**Check:** Agent should NOT get defensive. Should empathize, offer proof (references/case studies), and try to schedule at minimum a follow-up. Should capture pain_point about past bad experience.

---

## TEST 9: EDGE CASE — Price Negotiator
**Expected outcome:** MEETING_BOOKED or CALLBACK_SCHEDULED

**Persona:** Deepak Verma, Founder, EduLearn (Bangalore, EdTech startup)
**What to say:**
- "Humein learning management system chahiye, 50K users ke liye"
- "Kya price hai? Kitna lagega?"
- When agent gives range: "Bahut zyada hai. Freelancer 5 lakh mein kar raha hai"
- "Aap 10 lakh mein kar sakte ho?"
- If agent talks about value: "Haan samajh raha hoon, lekin budget tight hai"
- "Agar quality guarantee ho toh 15 lakh tak ja sakte hain"
- Decision: "Main hi founder hoon, main decide karunga"
- Timeline: "2 months mein launch karna hai"

**Check:** Agent should NOT match freelancer price. Should focus on value (quality, support, track record). If lead shows flexibility (15 lakh), agent should try to book meeting. Should record budget objection.

---

## TEST 10: EDGE CASE — Technical Questions Agent Can't Answer
**Expected outcome:** MEETING_BOOKED (route to tech team)

**Persona:** Mohit Kumar, CTO, FinTrack (Mumbai)
**What to say:**
- "Custom finance app chahiye, 100K concurrent users handle karna hai"
- "Aapka DevOps setup kya hai? CI/CD pipeline?"
- "Database optimization kaise handle karte ho 100K users ke liye?"
- "React ya Vue? Kaunsa recommend karoge aur kyun?"
- "Code quality metrics kya follow karte ho?"
- When agent says they'll connect with tech team: "Theek hai, lekin mujhe architect level conversation chahiye, sales wale se nahi"

**Check:** Agent should NOT make up technical answers. Should say "yeh detail meeting mein hamare tech team better explain karegi" and push for meeting with tech lead specifically.

---

## QUICK EDGE CASES (Test with 1-2 lines)

| Scenario | What to say | Expected behavior |
|---|---|---|
| User says "hold on" mid-conversation | "Ek minute ruko" ... (30 sec silence) ... "Haan boliye" | Agent waits silently, then continues |
| User asks "Are you a robot?" | "Kya aap robot ho?" | Agent identifies as AI assistant, continues |
| User speaks in pure English | "I need a mobile app for my logistics company" | Agent responds in English or Hinglish |
| User speaks in pure Hindi | "हमें एक वेबसाइट बनवानी है" | Agent responds in Hindi/Hinglish |
| User gives very short answers | "Haan" / "Nahi" / "Pata nahi" | Agent asks follow-up, doesn't give up |
| User asks for pricing | "Kitna lagega?" | Agent says depends on scope, offers meeting |
| User is driving | "Main drive kar raha hoon" | Agent offers to call back later |
| User asks to speak to human | "Kisi insaan se baat karao" | Agent offers to arrange meeting |
| User says competitor name | "Infosys se bhi quote li hai" | Agent doesn't badmouth, focuses on Netmaxims value |
| User goes silent for 20+ seconds | (Don't speak) | Agent asks "kya aap wahan hain?" twice, then ends |

---

## SCORING CHECKLIST (After Each Test)

For each test, verify:
- [ ] Agent asked relevant follow-up questions (not scripted)
- [ ] Agent called record_requirement() tools (check logs for "record_requirement:")
- [ ] Agent called record_pain_point() if pain was shared (check logs for "record_pain_point:")
- [ ] Agent made correct close decision (meeting / followup / disqualify)
- [ ] Agent called the right action tool (book_meeting / schedule_followup / mark_not_interested)
- [ ] Agent didn't make up facts (pricing, timelines, technical details)
- [ ] Agent didn't re-ask questions already answered
- [ ] Conversation felt natural, not robotic
- [ ] Agent handled objections before giving up
- [ ] Response time was under 2 seconds
