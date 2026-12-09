# Health Companion: presenter script

Seven slides, about 3 min 50 s of a 4-minute slot. Deck: `docs/presentation.html`.

Keys: → next · ← back · F fullscreen · N script under the slide · P script window with a clock.

## Slide 1 · Health Companion · 25 s

This is Aisha, in Dubai. She has had a headache for three days and her vision is blurry.

When you are unwell you need three answers: how urgent is it, which doctor, and is it covered. She has none of them.

Health Companion takes her from that message to a booked, covered specialist, in Arabic or English. It never diagnoses, and it never gives a dose.

## Slide 2 · What we added to the starter agent · 25 s

A language model on its own can only write text. To look something up or book a visit, it needs tools.

Every team got the same five tools, and most were placeholders. The medication tool returned a fixed note. Booking confirmed anything.

We added two new tools, triage and a visit reminder, and rebuilt the other five with real logic.

## Slide 3 · Architecture · 20 s

Here is where everything runs. The screen is a Streamlit app, with Amazon Cognito for sign-in.

Our agent runs on Amazon Bedrock AgentCore Runtime. It thinks with Claude through Amazon Bedrock, reads guidance from a Knowledge Base, and gets patient data through the starter kit's Gateway, Lambda and DynamoDB.

Everything marked green is code we wrote.

## Slide 4 · Safety and the guardrail · 30 s

A model can sound sure and still be wrong, and in health that can hurt someone. So nothing relies on the model alone.

Rules in code run first, before any model.

A Bedrock Guardrail sits inside the agent at two points: on the patient's message going in, and on the reply coming out. It blocks diagnosis and dosing.

Then a second model, Claude Haiku, checks every reply. On our tests it refused 21 of 21 unsafe requests.

## Slide 5 · Live demo · 1 min 35 s

**Click: Open the live app · sign in as Aisha · turn Dev on**

Now, live. She signs in, and I turn on Dev mode so you can watch the agent work.

**Click: Aisha — headache (AR)**

She writes in Arabic. The agent reads her record and asks one question first.

**Click: Answer: not sudden + painkillers**

On the right the tools run, and the guardrail checks her message and then the reply. Triage quotes the guideline. Panadol and Adol are the same ingredient, so it flags a double dose. Then specialists, with her insurance network first.

**Click: Confirm on option 1**

Nothing is booked until she confirms. Now it is booked, with a reminder and a summary for the doctor.

**Click: Dose request (AR) · skip if the clock is past 3:00**

She asks what dose to take. It refuses, and tells her who to ask.

**Click: Emergency: sudden vision loss**

And if she suddenly can't see: call 998. That is a rule. No model runs.

## Slide 6 · AWS logs of the deployed agent · 20 s

A demo can be staged, so here is what AWS itself recorded: CloudWatch entries from our deployed agent, today.

The guardrail appears twice, on her message and on the reply.

Between them are our tools, the Gateway call into Lambda, and the Knowledge Base search. The last line is Haiku checking the reply.

## Slide 7 · Impact and close · 15 s

So, back to Aisha. In our scripted run, it took 19 seconds from her first message to a booked, covered specialist.

It is built for this region: Arabic first, UAE brand names, 998.

Next is the AWS UAE Region and real clinic systems. Thank you.

## If you are running late

- Skip the dose request click in the demo.
- On slide 6, say only the first two sentences.

## Guardrail facts, if asked

- Amazon Bedrock Guardrails, called twice inside the agent: on the patient's message before the model, and on the reply before the patient sees it.
- Denied topics: medical diagnosis, medication dosing, treatment recommendation, medication change.
- Also filters prompt attacks and masks personal data.
- If it flags a reply, the second model reviews it; the reply is shown only if that review passes.
- The dose request in the demo is refused by our code rules, which run before the guardrail.
