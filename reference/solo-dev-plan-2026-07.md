# Solo-Dev Plan: Making Money From These Ideas With No Team
*July 2026 · Rebecca Clarke · directional, no hard numbers*

## The one decision that matters: pick the winnable game
You are one developer with no marketing or business support. That fact — not the quality of the idea — determines what can work. It rules the supervisor-training idea *out as a starting point*, because it sells into high-liability enterprises (finance, healthcare, industrial): long sales cycles, procurement, compliance review, and trust a solo unknown can't manufacture. That's the graveyard for solo founders.

It rules the **efficiency / compute-frugal lane *in***, because that buyer is *another developer* who adopts tools bottom-up, for free, without a meeting, reachable through a GitHub repo and a good post. Distribution is the thing that kills solo founders, and this is the only one of the two where a solo dev owns a viable distribution channel.

**Decision: build the efficiency lane first, developer-led and open-source-first. Keep supervisor-training as a possible later move once you have an audience and credibility.**

## Narrow it until it's shippable in weeks
"Efficiency tooling" is still too big for one person. Cut it to the smallest thing that produces the wedge from the briefs — *the number that makes invisible waste visible*. Concretely: a library/CLI that instruments an existing RAG or agent pipeline and reports tokens, cost, latency, and a quality score per call, then surfaces the waste — repeated queries a cache would kill, over-retrieval loops, oversized context, a call that a cheaper model could have handled. Ship the thermometer before the cure. The optimizer (routing, caching) comes *after* people trust the measurement.

Why this specific wedge: it's buildable solo in weeks not quarters, it's the exact RAG/eval/trace stack you're already learning, it requires zero integration commitment from the user (read-only instrumentation), and it's the on-ramp to everything else — you can't sell the fix until you've shown the problem.

## The strategy: open-source core, distribution-first, paid layer later
The proven playbook for a solo dev with no GTM is open-source-led growth. The free tool is the marketing; you don't need a marketing team because the artifact *is* the channel.

**Front-load distribution — this is the part solo devs skip and then fail.** Start building an audience the day you start building the tool, not after. Build in public: post the problem and your progress where your buyer already is (the AI-engineering corners of X, LinkedIn, Hacker News, relevant subreddits, dev Discords). You are not selling yet — you're accumulating the people who'll try the repo on day one. A launch to nobody is the default solo failure.

**Monetize the layer the individual dev can't self-host.** The open-source tool stays free and drives adoption; you charge for the hosted/team version — the dashboard that persists history across a team, the shared trend line, alerts when waste crosses a threshold, the "value per dollar/watt" reporting a manager wants. Individuals adopt free; teams pay for the shared surface. Don't build the paid layer until the free one has real users.

## Validate willingness to pay before over-building
The solo failure mode after "no distribution" is "built the wrong thing beautifully." Before you build the paid layer, get ~10 real users on the free tool and talk to them. You're listening for one thing: does the waste number make them *do* something? If people run it, see the number, and shrug, the diagnostic isn't painful enough yet — fix that before building anything to sell. If people run it and immediately ask "can you just fix this for me," that's your paid product telling you what it is.

## Rough sequence
1. **Weeks 0–4 — build the thermometer + start posting.** Ship the open-source instrumentation tool. Begin building in public the same week. Goal: a repo that produces a compelling waste/quality number on someone's real pipeline.
2. **Weeks 4–12 — get to ~10–20 real users, learn.** Push the repo everywhere your buyer hangs out. Talk to everyone who tries it. Goal: evidence the number changes behavior, and a clear read on what they'd pay to have solved.
3. **Months 3–6 — build the paid layer for the pain they named.** Hosted history, team dashboard, alerting, or the actual optimizer (routing/caching) if that's what they begged for. Charge. Goal: first paying users, however few.
4. **Later — expand toward the second idea *if* it earns it.** Once you have an audience and a track record, the supervisor-training / calibration idea becomes reachable, because you're no longer a solo unknown and the trace-instrumentation you've built is literally the same plumbing.

## The hedge that makes this low-risk for you specifically
You're job-searching. That's not a conflict with this — it's what makes this the smartest possible move. Even if the business never makes real money, this project is the single best asset your job search could have: a public, technical, in-production artifact that proves you understand the exact things the market is paying for (evals, cost/efficiency, orchestration) and that only ~half of teams running agents in production have figured out. Build-in-public turns your work into visible credibility that recruiters and hiring managers find *on their own*. So the failure case still pays: worst outcome is you get hired off the strength of it. Very few bets have that shape — genuinely asymmetric, cheap downside, and the downside is a job offer.

## What to do this week
Don't quit the job search; run this alongside it. Pick the single pipeline you'll instrument first (your own Phonemenal project is a fine test subject), define the one number the tool will output, and write the first "here's what I'm building and why" post before you've finished building it. The post costs an hour and starts the distribution clock, which is the resource you're actually short on.

## The one-paragraph version
Build one thing: an open-source tool that shows AI developers where their inference spend and quality are leaking, because that's the only one of your two ideas a solo dev can actually distribute. Give it away, build an audience in public from day one, talk to your first users obsessively, and charge for the team dashboard once people are hooked. Treat the whole thing as a job-search hedge — if it doesn't become a business, it becomes the portfolio piece that gets you hired. Keep the supervisor-training idea in your back pocket for when you have an audience and it's no longer a cold enterprise sale.
