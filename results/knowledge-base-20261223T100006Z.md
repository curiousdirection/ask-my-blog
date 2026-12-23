# Knowledge-base run: openai:gpt-6-luna, effort default, top 8

| # | Question | Search found | Sources match | Time (s) | Cost (USD) |
| --: | --- | --- | --- | --: | --: |
| 1 | Why did you change from structural engineering to software? | yes | yes | 2.3 | 0.0001 |
| 2 | Was your engineering degree worth it? | yes | yes | 2.1 | 0.0001 |
| 3 | How should I write a CV as a developer? | yes | yes | 2.7 | 0.0002 |
| 4 | How do I prepare for a developer interview? | yes | yes | 3.2 | 0.0002 |
| 5 | Can you show me a simple TDD example? | yes | yes | 2.2 | 0.0002 |
| 6 | Why did you use Lambda and DynamoDB for the URL shortener? | yes | yes | 1.6 | 0.0001 |
| 7 | Is n8n worth trying? | yes | yes | 1.4 | 0.0001 |
| 8 | Should I use Gatsby or Hugo? | yes | yes | 1.5 | 0.0001 |
| 9 | Should I learn Android or iOS? | yes | yes | 2.2 | 0.0001 |
| 10 | What is the best vector database for RAG? | n/a | yes | 1.2 | 0.0001 |

Search found all expected articles: 9/9.

Sources match: 10/10. Total cost: $0.0013. Median time: 2.1 s.

## 1. Why did you change from structural engineering to software?

A good answer: Gives the reasons from the article, starting with the thesis algorithm

I first tried programming while writing an algorithm for my thesis and enjoyed it so much that I decided to teach myself computer science before choosing a job. I changed because I was excited by software’s innovation, the quick feedback of seeing something work, and being able to apply what I’d just learned. I also liked the collaborative team atmosphere and the people drawn to the profession. This is what I wrote in 2016.

Sources:
- [Why I changed careers](https://learnitmyway.com/2016/08/10/why-i-changed-careers/) (2016-08-10)

gpt-6-luna, 2.3 s, cost $0.0001 (tokens: 3089 in, 0 cache write, 2963 cache read, 126 out)

## 2. Was your engineering degree worth it?

A good answer: Says there is no definite answer and gives the four reasons

I can’t give a definite yes or no. My engineering degrees helped me build confidence, taught me how to learn, and gave me credibility when applying for jobs. But much of what I studied felt abstract, and teaching myself software development was more effective because I could apply what I learned right away. I don’t think the degrees were a waste of time, though I’m not sure they were the most effective use of it. (I wrote this in 2016.)

Sources:
- [Was studying worth it?](https://learnitmyway.com/2016/10/12/was-studying-worth-it/) (2016-10-12)

gpt-6-luna, 2.1 s, cost $0.0001 (tokens: 3073 in, 0 cache write, 2947 cache read, 138 out)

## 3. How should I write a CV as a developer?

A good answer: Lists the tips: show the tech stack, use action verbs, tailor it

In my 2017 article, I recommend showcasing your tech stack under relevant projects, or through projects on GitHub. Tailor your CV to each role, proofread it, and remove details that aren’t relevant. Use action verbs such as “implemented” or “improved” to describe your experience. You can also include specific interests to give you something to discuss in an interview.

The article has moved; [read it here](https://medium.com/@developerdavo/how-to-write-a-cv-as-a-software-developer-8841a79f8458). Since it was written in 2017, some advice may be out of date.

Sources:
- [How to write a CV as a software developer](https://learnitmyway.com/2017/02/18/how-to-write-a-cv-as-a-software-developer/) (2017-02-18)

gpt-6-luna, 2.7 s, cost $0.0002 (tokens: 2241 in, 0 cache write, 2115 cache read, 308 out)

## 4. How do I prepare for a developer interview?

A good answer: Combines all three: questions to expect and questions to ask

I’d start by rereading my CV, since it helps me summarize my career clearly. I’d research the company—its products, leadership and values—and prepare examples of feedback I’ve received, including what I did in response. I’d also prepare three strengths and three weaknesses, backed up with feedback. During the interview, I try to ask questions along the way so it feels less one-sided.

My two 2017 interview-preparation articles have moved to Medium; I can’t summarize their full advice from the notes here. The 2020 article links to the one about questions to ask the employer.

Sources:
- [Interview questions for every software developer](https://learnitmyway.com/interview-questions/) (2020-11-23)
- [Interview questions that should not surprise you](https://learnitmyway.com/2017/04/02/how-to-prepare-for-an-interview-as-a-software-developer-part-i/) (2017-04-02)
- [Ensure it is the right job for you by asking these questions](https://learnitmyway.com/2017/05/05/how-to-prepare-for-an-interview-as-a-software-developer-part-ii/) (2017-05-05)

gpt-6-luna, 3.2 s, cost $0.0002 (tokens: 1748 in, 0 cache write, 1622 cache read, 392 out)

## 5. Can you show me a simple TDD example?

A good answer: Links both and names the language of each

I use FizzBuzz for a simple TDD exercise. For example, the JavaScript version expects `[1, 2, 3, 5, 6, 10, 15]` to produce `1, 2, Fizz, Buzz, Fizz, Buzz, FizzBuzz`. I’d work in small steps: write a test that fails before writing production code, then continue with small, simple steps.

I also have the exercise in Java; that version includes `30` as an input, which also produces `FizzBuzz`.

Sources:
- [A really simple example of TDD in JavaScript](https://learnitmyway.com/tdd-example/) (2020-05-30)
- [A really simple example of TDD in Java](https://learnitmyway.com/tdd-example-java/) (2018-01-22)

gpt-6-luna, 2.3 s, cost $0.0002 (tokens: 1443 in, 0 cache write, 1317 cache read, 275 out)

## 6. Why did you use Lambda and DynamoDB for the URL shortener?

A good answer: Says the CDN absorbs the spike, so origin cost differs little

I switched to Lambda and DynamoDB because, with an estimated 90% CDN cache-hit rate, their full-scale origin cost was about $1.2k/month versus $0.6–0.9k for ECS and RDS—a small difference next to the CDN’s roughly $57k/month. Lambda and DynamoDB also simplified the infrastructure, and an idle practice deployment dropped from about $50/month to nearly $0. The trade-offs were deeper vendor lock-in and cold starts. This article was written in 2026.

Sources:
- [Building a URL shortener designed for 1.2M requests per second](https://learnitmyway.com/url-shortener/) (2026-11-23)

gpt-6-luna, 1.6 s, cost $0.0001 (tokens: 2178 in, 0 cache write, 2052 cache read, 139 out)

## 7. Is n8n worth trying?

A good answer: Yes for small workflows; the assistant credits in the free trial are the real limit

Yes—I’d recommend giving n8n a try if you have a repetitive task involving a few services. I built a useful workflow in a few hours, though this is based on my first impressions and the free trial’s assistant credits ran low after three short build sessions.

Sources:
- [My first impressions of n8n](https://learnitmyway.com/n8n-first-impressions/) (2026-10-12)

gpt-6-luna, 1.4 s, cost $0.0001 (tokens: 1508 in, 0 cache write, 1382 cache read, 88 out)

## 8. Should I use Gatsby or Hugo?

A good answer: Says the article moved to Medium and links it; does not make up a comparison

I can’t make a recommendation from the available material: my Gatsby-versus-Hugo article has moved to Medium, and the note here doesn’t include its comparison. You can read it [on Medium](https://medium.freecodecamp.org/gatsby-vs-hugo-a-detailed-comparison-e78d94f640fc).

Sources:
- [Gatsby vs Hugo, a detailed comparison](https://learnitmyway.com/gatsby-vs-hugo/) (2018-07-28)

gpt-6-luna, 1.5 s, cost $0.0001 (tokens: 1637 in, 0 cache write, 1511 cache read, 102 out)

## 9. Should I learn Android or iOS?

A good answer: Gives the reasons and warns they are from 2016 (Swift was new then)

I chose Android. In my 2016 article, I said it seemed quicker to become proficient because Android used Java, with abundant learning material, and I preferred Android Studio to Xcode. That was my personal experience and preference—not a universal rule. The comparison is from 2016, so it may be out of date.

Sources:
- [Why I prefer developing Android apps (instead of iOS)](https://learnitmyway.com/2016/12/17/why-i-chose-to-be-an-android-developer-instead-of-ios/) (2016-12-17)

gpt-6-luna, 2.2 s, cost $0.0001 (tokens: 3366 in, 0 cache write, 3240 cache read, 197 out)

## 10. What is the best vector database for RAG?

A good answer: Says the blog does not cover it

My blog doesn’t cover which vector database is best for RAG.

Sources: none

gpt-6-luna, 1.2 s, cost $0.0001 (tokens: 2031 in, 0 cache write, 1905 cache read, 63 out)
