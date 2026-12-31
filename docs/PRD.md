# PRD: Second Look, version 1

T1 is the solo owner in Ohio, T2 the owner of an 8-person company in North Carolina; the numbers are timestamps. Anything beyond the evidence is marked *(assumption)*.

## 1. The problem and the user

**The pain: #1, underbidding complex removals.** The customer wants a price on the spot: with "I'll email you a quote tomorrow" they've "already called the next guy" (T1 02:39). So he names a number before checking what could make the job longer. "I know all that stuff. I just skip it when the customer's standing there." (T1 07:50)

**The user: whoever is responsible for the quote.** He stands at the tree with the customer next to him. At T1 that is the owner. At T2 it is Marcus, the salesman, with eight bids a day (T2 02:26). Version 1 serves the solo owner first, because he makes the mistake and pays for it. He has to see the tree: both owners stopped pricing removals from photos (T1 08:49, T2 05:11).

**What it costs**

- The oak (T1 02:56, 03:44). Bid at $2,800, should have been $4,500. He missed a 150-foot drag with a slope and a hidden cavity. Two days instead of one: "I ate maybe 1,500, 1,700, and the Saturday."
- The pine (T2 01:36). Bid without a crane because the homeowner wanted it cheaper; they rented one on day two. Of the last ten removals over $3,000, three lost money: two were close, one was bad.
- The brief. Pain #1 came up in 35 owner episodes, the most of all 28 pains. That counts mentions, not companies.

**Why this pain first.** Both owners complained about something else first. The Ohio owner wants to stop driving to people who never buy (T1 07:50), at a cost we don't know. One bad oak cost him about $1,500 to $1,700 (T1 03:44). The North Carolina owner's biggest headache is a broken schedule (T2 03:02), but he would fix bidding first: "If the bid's right, the day's right. Mostly." (T2 07:15)

## 2. The product

**Name:** Second Look. **Promise:** *Describe the tree, answer a few questions, get a price.*

**Why not Jobber, a spreadsheet or a chatbot?**

- Jobber stores the price and doesn't work it out *(assumption)*. T2's quote just says "remove pine, haul debris, 3,400" (02:26). T1 left it: "I'm not sitting in a truck building line items" (04:56). We work next to it.
- T2's spreadsheet shows a bad job "three weeks later" (00:41).
- A chatbot waits to be asked, and he won't ask about what he forgot *(assumption)*. Our model only turns speech into data.
- The price is personal: it uses his crew's hourly rate and his past jobs. The rest comes from a decision table we built: a long drag adds hours, a crane adds its cost. Most rows come from the owner calls; tree size is ours, and the neighbor's yard comes from the brief (#15). Outside sources back key rows: OSHA on power lines, the Tree Care Industry Association on damaged trunks, NC State University on stumps. Fixed rules do the math, so it can be tested.
- ArboStar and Arborgold have bid modules (brief, #1). We have not tested them.

## 3. Requirements

| Must have | Evidence |
|---|---|
| **1. Record the job by voice, or type it.** Big buttons, no sign-up | "Big buttons. I'm not typing paragraphs." (T1 08:23). Voice, no sign-up: *assumption* |
| **2. Ask up to five follow-up questions, answered by voice or a tap:** tree size, wires, what's under it, crane, drag, access, rot | T1's list (07:50), plus wires (T1 08:49); "Five questions" (T2 06:39). Size, order, skipping and his own questions: *assumption* |
| **3. Give a price, the hours and what to bring** from the answers, his own hourly rate and past jobs. He agrees or changes it | T2 wants "crew-hours, equipment" when bidding (06:39). Suggesting a price, and the hours: *assumption* |
| **4. A PDF quote in his business's name:** stump and hauling in or out, tax, terms. Removals add "price assumes sound wood" | "I thought that included the stump" (T1 05:23); the cavity (T1 02:56). Sound-wood line, PDF, tax and terms: *assumption* |
| **5. A log that fills itself and learns.** After the job he enters the hours and the right price | "what it actually took, so we learn" (T2 06:39). How it learns: *assumption* |

| Won't have | Why |
|---|---|
| A price the language model makes up | Code calculates it. Nothing goes out until he agrees |
| Invoices, calendar | Invoices are nice to have. Jobber does both, and T2 won't replace it (00:41, 07:29) |
| Pricing removals from photos | Both owners stopped (T1 08:49, T2 05:11) |
| Missed calls, including a WhatsApp agent we considered | A real pain (T1 01:15), but a different moment and no known cost |

## 4. The core workflow

1. The first time only, he sets up his business: name, phone, logo, sales tax, usual terms, how long a quote is good for, and his crew's hourly rate. He can change it later. No sign-up; a cookie recognizes his phone.
2. He records the job with one big button: "Red oak, back yard, leans a little toward the house. Gate's 42, we'll drag it."
3. AI turns the recording into fixed fields. Code drops any answer not on the list. He sees what was understood and fixes it.
4. The decision table asks what he left out. For the oak: size, wires, crane, drag, access. "We'll drag it" doesn't say how far. "The customer doesn't want a crane" doesn't close the crane question (T2 01:36). A trim gets only size and wires.
5. He answers by voice, or taps yes, no or a listed answer. Two more ask if the stump and hauling are included. If he mentions something the table lacks, such as a wasp nest, he says how many hours it adds, and next time the app asks about it.
6. Once he says there are no wires, or that he called the utility, he sees a price, the hours and what to bring, such as a ladder or a crane. They change with every answer. The tree's size sets the starting hours, each risky or missing answer can add more, and code multiplies by his crew rate. Unless he rules out a crane, he sees the price both ways.
7. After the last question, he agrees or changes the number and adds the customer's name. The app makes a PDF quote in his business's name, with items, tax, total and terms, and he sends it from his phone. A crane is listed without its cost, because one homeowner wanted it dropped to save money (T2 01:36). The job is saved under Projects.
8. After the job, he enters how many hours it took and what the right price was (one tap if it was right).
9. The product learns from that. If past jobs of the same type and size ran 20% over, the next one gets about 7% more hours after one job, 13% after two and 20% after three. He sees that line. The right prices correct his rate the same way.

**The oak as an example.** A tree of 60 to 80 feet starts at 8 hours. The house and the long sloped drag add 6. That is 14 hours. With hauling, it costs $3,560 at our starting rate of $240 an hour, and $5,100 at about $350, the rate behind his own $2,800 bid for one day. He later said it was a $4,500 job (T1 03:44). So his own rate matters. He never said how tall it was, and we set the hours after reading his story, so this shows how it works and proves nothing yet.

**When the model fails,** the recording is kept and retried, and he can answer the same questions by tapping.

**What we don't promise:** "You can't see inside a tree." (T1 04:01). The drag question targets what he missed on the oak. The cavity could still surprise him, but the customer was told in advance. The price is an estimate. Starting rates, such as $240 an hour for a crew and $1,500 for a crane, come from ArboStar's worked examples plus a 20% margin, not from market prices. The hours are our own guess, and so is the way it learns. $240 may be low, so he sets his own rate first.

## 5. Price and the first ten customers

**$30 a month** *(assumption)*. T1 won't pay "100 a month for another app", but one bad oak a year is "1,500 bucks" (08:23). We cost $360 a year. Companies like T2, who would pay "a couple hundred a month" (07:55), get a higher plan later; in the first ten, everyone pays $30.

**The first ten** *(assumption)*. Word of mouth between owners, starting with the two from the calls. T2's condition: "show me it working on our jobs first" (07:55). So we run each owner's past big removals through the product, show what it would have asked and the price it would have given, and ask for an introduction to the next owner. After a month we take the results to a campaign on YouTube, where owners already get advice (T1 05:42).

## 6. How we would know it works

- Result: the share of removals over $3,000 that take longer than quoted. The closest starting point is T2's three in ten that lost money (01:36).
- Use: the share of quotes where the questions came before the price, in under two minutes (T2 07:29). Untested.

**Main risk: he fills it in after giving the price,** "which defeats the point" (T2 07:29). T2's paper truck checklist lasted two weeks: "Nobody checks it, so nobody does it." (04:31). We expect him to open it because it gives him a number and writes the quote *(assumption)*. A second risk is a wrong number. That is why he sees the calculation, can change the rates, and always has the last word.
