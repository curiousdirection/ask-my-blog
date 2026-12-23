# Knowledge-base run: openai:gpt-6-luna, effort default, top 8

| # | Question | Search found | Sources match | Time (s) | Cost (USD) |
| --: | --- | --- | --- | --: | --: |
| 1 | Why did you change from structural engineering to software? | yes | yes | 3.8 | 0.0004 |
| 2 | Was your engineering degree worth it? | yes | yes | 3.1 | 0.0004 |
| 3 | How should I write a CV as a developer? | yes | yes | 2.6 | 0.0004 |
| 4 | How do I prepare for a developer interview? | yes | no | 4.9 | 0.0006 |
| 5 | Can you show me a simple TDD example? | yes | yes | 2.2 | 0.0003 |
| 6 | Why did you use Lambda and DynamoDB for the URL shortener? | yes | yes | 1.8 | 0.0003 |
| 7 | Is n8n worth trying? | yes | yes | 1.2 | 0.0002 |
| 8 | Should I use Gatsby or Hugo? | yes | yes | 1.9 | 0.0003 |
| 9 | Should I learn Android or iOS? | yes | yes | 2.1 | 0.0005 |
| 10 | What is the best vector database for RAG? | n/a | yes | 1.1 | 0.0003 |

Search found all expected articles: 9/9.

Sources match: 9/10. Total cost: $0.0039. Median time: 2.2 s.

## 1. Why did you change from structural engineering to software?

A good answer: Gives the reasons from the article, starting with the thesis algorithm

I first tried programming while writing an algorithm for my thesis, and enjoyed it enough to teach myself computer science before committing to a job. I changed because I was drawn to the innovation in software, the quick feedback of seeing my work produce results, and being able to apply what I learned right away. I also liked the collaborative team atmosphere and the people in the profession. This post was written in 2016.

Sources:
- [Why I changed careers](https://learnitmyway.com/2016/08/10/why-i-changed-careers/) (2016-08-10)

gpt-6-luna, 3.8 s, cost $0.0004 (tokens: 3089 in, 2963 cache write, 0 cache read, 125 out)

## 2. Was your engineering degree worth it?

A good answer: Says there is no definite answer and gives the four reasons

I don’t have a definite answer. My engineering degrees weren’t a waste of time: the master’s taught me persistence and helped build my confidence, and a degree gave me credibility when applying for jobs. But much of what I studied felt too abstract, and teaching myself software development was more effective because I could apply what I learned straight away. I still wonder whether I could have gained similar life experience in less time. This is my view as of 2016.

Sources:
- [Was studying worth it?](https://learnitmyway.com/2016/10/12/was-studying-worth-it/) (2016-10-12)

gpt-6-luna, 3.1 s, cost $0.0004 (tokens: 3073 in, 2947 cache write, 0 cache read, 136 out)

## 3. How should I write a CV as a developer?

A good answer: Lists the tips: show the tech stack, use action verbs, tailor it

My CV article was written in 2017 and has since moved to [Medium](https://medium.com/@developerdavo/how-to-write-a-cv-as-a-software-developer-8841a79f8458). Its tips are to showcase your tech stack through projects or relevant self-study, describe experience with action verbs, tailor your CV to each position, and include specific interests that can give you something to discuss in an interview. Since the advice is from 2017, it may be out of date.

Sources:
- [How to write a CV as a software developer](https://learnitmyway.com/2017/02/18/how-to-write-a-cv-as-a-software-developer/) (2017-02-18)

gpt-6-luna, 2.6 s, cost $0.0004 (tokens: 2241 in, 2115 cache write, 0 cache read, 332 out)

## 4. How do I prepare for a developer interview?

A good answer: Combines all three: questions to expect and questions to ask

I’d start by rereading my CV, since it helps me summarize my career. I’d research the company—its products, leadership and values—and prepare examples of strengths and constructive feedback I’ve acted on. I’d also prepare questions to ask, and try to raise them during the interview rather than leaving everything until the end. These suggestions come from my 2020 article. I also wrote interview-preparation articles in 2017; they’ve moved to Medium, so the notes available here don’t include their full advice. [Questions to ask the employer](https://medium.com/@developerdavo/ensure-it-is-the-right-job-for-you-by-asking-these-questions-e68dcf3d1bd4).

Sources:
- [Interview questions for every software developer](https://learnitmyway.com/interview-questions/) (2020-11-23)
- [Ensure it is the right job for you by asking these questions](https://learnitmyway.com/2017/05/05/how-to-prepare-for-an-interview-as-a-software-developer-part-ii/) (2017-05-05)

gpt-6-luna, 4.9 s, cost $0.0006 (tokens: 1748 in, 1622 cache write, 0 cache read, 730 out)

## 5. Can you show me a simple TDD example?

A good answer: Links both and names the language of each

I use FizzBuzz as a simple TDD exercise. In the JavaScript example, the input `[1, 2, 3, 5, 6, 10, 15]` should produce `1, 2, Fizz, Buzz, Fizz, Buzz, FizzBuzz`.

My key points are: don’t write production code before you have a failing test, and keep each step small and simple. The Java version is an older article from 2018; it uses the same exercise, with `30` added to the example input. The JavaScript version was written in 2020.

Sources:
- [A really simple example of TDD in JavaScript](https://learnitmyway.com/tdd-example/) (2020-05-30)
- [A really simple example of TDD in Java](https://learnitmyway.com/tdd-example-java/) (2018-01-22)

gpt-6-luna, 2.2 s, cost $0.0003 (tokens: 1443 in, 1317 cache write, 0 cache read, 250 out)

## 6. Why did you use Lambda and DynamoDB for the URL shortener?

A good answer: Says the CDN absorbs the spike, so origin cost differs little

I switched from ECS Express Mode and RDS to Lambda and DynamoDB after comparing costs. With the CDN assumed to handle about 90% of requests, the origin costs were close at full scale—about $1.2k/month for Lambda and DynamoDB versus $0.6–0.9k for ECS and RDS—and that difference was small compared with the CDN’s estimated $57k/month. Lambda and DynamoDB also simplified the infrastructure, and my practice deployment went from about $50/month to nearly $0 while idle. The trade-offs were deeper vendor lock-in and cold starts. This article was written in 2026.

Sources:
- [Building a URL shortener designed for 1.2M requests per second](https://learnitmyway.com/url-shortener/) (2026-11-23)

gpt-6-luna, 1.8 s, cost $0.0003 (tokens: 2178 in, 2052 cache write, 0 cache read, 161 out)

## 7. Is n8n worth trying?

A good answer: Yes for small workflows; the assistant credits in the free trial are the real limit

Yes—I’d recommend giving n8n a try if you have a repetitive task involving a few services. I built a useful workflow in a few hours, though the 14-day free trial’s assistant credits were a real limit. This is based on my first impressions, written in 2026.

Sources:
- [My first impressions of n8n](https://learnitmyway.com/n8n-first-impressions/) (2026-10-12)

gpt-6-luna, 1.2 s, cost $0.0002 (tokens: 1508 in, 1382 cache write, 0 cache read, 94 out)

## 8. Should I use Gatsby or Hugo?

A good answer: Says the article moved to Medium and links it; does not make up a comparison

I wrote a detailed Gatsby-versus-Hugo comparison, but it has moved to [Medium](https://medium.freecodecamp.org/gatsby-vs-hugo-a-detailed-comparison-e78d94f640fc).

Sources:
- [Gatsby vs Hugo, a detailed comparison](https://learnitmyway.com/gatsby-vs-hugo/) (2018-07-28)

gpt-6-luna, 1.9 s, cost $0.0003 (tokens: 1637 in, 1511 cache write, 0 cache read, 152 out)

## 9. Should I learn Android or iOS?

A good answer: Gives the reasons and warns they are from 2016 (Swift was new then)

I chose Android. In my 2016 article, I said it seemed quicker to become proficient because Android uses Java and there was plenty of learning material; I also preferred Android Studio to Xcode. That’s my experience and preference, not a universal rule—and the comparison is from 2016, so it may be out of date.

Sources:
- [Why I prefer developing Android apps (instead of iOS)](https://learnitmyway.com/2016/12/17/why-i-chose-to-be-an-android-developer-instead-of-ios/) (2016-12-17)

gpt-6-luna, 2.1 s, cost $0.0005 (tokens: 3366 in, 3240 cache write, 0 cache read, 195 out)

## 10. What is the best vector database for RAG?

A good answer: Says the blog does not cover it

My blog does not cover which vector database is best for RAG.

Sources: none

gpt-6-luna, 1.1 s, cost $0.0003 (tokens: 2031 in, 1905 cache write, 0 cache read, 33 out)
