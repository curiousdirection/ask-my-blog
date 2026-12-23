# Knowledge-base run: openai:gpt-6-luna, effort default, top 8

| # | Question | Search found | Sources match | Time (s) | Cost (USD) |
| --: | --- | --- | --- | --: | --: |
| 1 | Why did you change from structural engineering to software? | yes | yes | 2.8 | 0.0004 |
| 2 | Was your engineering degree worth it? | yes | yes | 1.7 | 0.0001 |
| 3 | How should I write a CV as a developer? | yes | yes | 4.4 | 0.0002 |
| 4 | How do I prepare for a developer interview? | yes | yes | 3.6 | 0.0003 |
| 5 | Can you show me a simple TDD example? | yes | yes | 3.4 | 0.0004 |
| 6 | Why did you use Lambda and DynamoDB for the URL shortener? | yes | yes | 1.4 | 0.0001 |
| 7 | Is n8n worth trying? | yes | yes | 1.4 | 0.0002 |
| 8 | Should I use Gatsby or Hugo? | yes | yes | 1.7 | 0.0001 |
| 9 | Should I learn Android or iOS? | yes | yes | 2.5 | 0.0002 |
| 10 | What is the best vector database for RAG? | n/a | yes | 1.2 | 0.0003 |

Search found all expected articles: 9/9.

Sources match: 10/10. Total cost: $0.0023. Median time: 2.1 s.

## 1. Why did you change from structural engineering to software?

A good answer: Gives the reasons from the article, starting with the thesis algorithm

I first tried programming while writing an algorithm for my thesis, and enjoyed it enough to teach myself computer science before choosing a job. I changed because I was excited by the innovation in software, liked seeing results quickly and applying what I learned, and valued the collaborative team atmosphere and the people in the field. I wrote about these reasons in 2016.

Sources:
- [Why I changed careers](https://learnitmyway.com/2016/08/10/why-i-changed-careers/) (2016-08-10)

gpt-6-luna, 2.8 s, cost $0.0004 (tokens: 3089 in, 2963 cache write, 0 cache read, 113 out)

## 2. Was your engineering degree worth it?

A good answer: Says there is no definite answer and gives the four reasons

I don’t have a definite answer. My engineering degrees helped me build confidence, learn how to study, and gave me a credential that added credibility when applying for work. But much of the material felt too abstract, and teaching myself software development felt more effective because I could apply what I learned straight away. It wasn’t a waste of time, though I’m not sure it was the most effective use of six years. This was written in 2016.

Sources:
- [Was studying worth it?](https://learnitmyway.com/2016/10/12/was-studying-worth-it/) (2016-10-12)

gpt-6-luna, 1.7 s, cost $0.0001 (tokens: 3073 in, 0 cache write, 2947 cache read, 134 out)

## 3. How should I write a CV as a developer?

A good answer: Lists the tips: show the tech stack, use action verbs, tailor it

I suggest tailoring your CV to each job, proofreading it, and removing details that aren’t relevant. Showcase your tech stack under past projects or through GitHub, and include selected self-study—such as relevant courses, books, or podcasts. Use action verbs to describe your experience (for example, “implemented” or “improved”), and consider adding specific interests to give you something to discuss in an interview.

This advice is from my 2017 article, which has moved to [Medium](https://medium.com/@developerdavo/how-to-write-a-cv-as-a-software-developer-8841a79f8458); older advice may be out of date.

Sources:
- [How to write a CV as a software developer](https://learnitmyway.com/2017/02/18/how-to-write-a-cv-as-a-software-developer/) (2017-02-18)

gpt-6-luna, 4.4 s, cost $0.0002 (tokens: 2241 in, 0 cache write, 2115 cache read, 421 out)

## 4. How do I prepare for a developer interview?

A good answer: Combines all three: questions to expect and questions to ask

I’d start by reviewing my CV so I’m ready to summarize my career. I’d research the company—its products, leadership and values—and prepare an example of constructive feedback I received and how I acted on it. I’d also prepare three strengths and three weaknesses, backed by feedback, and think of questions to ask the interviewer.

I also wrote two interview-preparation articles in 2017, but they’ve moved to Medium: [part I](https://medium.com/@developerdavo/interview-questions-that-should-not-surprise-you-2ffed3f7d1b6) and [part II](https://medium.com/@developerdavo/ensure-it-is-the-right-job-for-you-by-asking-these-questions-e68dcf3d1bd4). Since they date from 2017, that advice may be out of date; I can’t describe their full contents here.

Sources:
- [Interview questions for every software developer](https://learnitmyway.com/interview-questions/) (2020-11-23)
- [Interview questions that should not surprise you](https://learnitmyway.com/2017/04/02/how-to-prepare-for-an-interview-as-a-software-developer-part-i/) (2017-04-02)
- [Ensure it is the right job for you by asking these questions](https://learnitmyway.com/2017/05/05/how-to-prepare-for-an-interview-as-a-software-developer-part-ii/) (2017-05-05)

gpt-6-luna, 3.6 s, cost $0.0003 (tokens: 1748 in, 0 cache write, 1622 cache read, 512 out)

## 5. Can you show me a simple TDD example?

A good answer: Links both and names the language of each

I use **FizzBuzz** as a simple TDD exercise. In my JavaScript example, the input `[1, 2, 3, 5, 6, 10, 15]` should produce `'1, 2, Fizz, Buzz, Fizz, Buzz, FizzBuzz'`.

My key rules are: don’t write production code before you have a failing test, and make each step as small and simple as possible. I also wrote an earlier Java version in 2018; it includes `30` in the input and expects another `FizzBuzz`.

Sources:
- [A really simple example of TDD in JavaScript](https://learnitmyway.com/tdd-example/) (2020-05-30)
- [A really simple example of TDD in Java](https://learnitmyway.com/tdd-example-java/) (2018-01-22)

gpt-6-luna, 3.4 s, cost $0.0004 (tokens: 1443 in, 1317 cache write, 0 cache read, 418 out)

## 6. Why did you use Lambda and DynamoDB for the URL shortener?

A good answer: Says the CDN absorbs the spike, so origin cost differs little

I switched to Lambda and DynamoDB because, with a CDN expected to serve about 90% of requests, the origin cost difference at full scale was negligible compared with the CDN’s cost. Lambda and DynamoDB also simplified the infrastructure, and the practice deployment went from about $50 a month to roughly $0 while idle. The trade-offs were deeper vendor lock-in and cold starts. This article was written in 2026.

Sources:
- [Building a URL shortener designed for 1.2M requests per second](https://learnitmyway.com/url-shortener/) (2026-11-23)

gpt-6-luna, 1.4 s, cost $0.0001 (tokens: 2178 in, 0 cache write, 2052 cache read, 117 out)

## 7. Is n8n worth trying?

A good answer: Yes for small workflows; the assistant credits in the free trial are the real limit

Yes. I’d recommend giving n8n a try if you have a repetitive task involving a few different services. I built a useful workflow in a few hours, though the 14-day free trial’s assistant credits were a real limit.

Sources:
- [My first impressions of n8n](https://learnitmyway.com/n8n-first-impressions/) (2026-10-12)

gpt-6-luna, 1.4 s, cost $0.0002 (tokens: 1508 in, 1382 cache write, 0 cache read, 82 out)

## 8. Should I use Gatsby or Hugo?

A good answer: Says the article moved to Medium and links it; does not make up a comparison

I can’t recommend Gatsby or Hugo from the material available here: my detailed comparison was written in 2018 and has moved to Medium. The note on this blog only provides the link, not the comparison itself, so I can’t say which one you should use.

[Read the moved comparison on Medium](https://medium.freecodecamp.org/gatsby-vs-hugo-a-detailed-comparison-e78d94f640fc).

Sources:
- [Gatsby vs Hugo, a detailed comparison](https://learnitmyway.com/gatsby-vs-hugo/) (2018-07-28)

gpt-6-luna, 1.7 s, cost $0.0001 (tokens: 1637 in, 0 cache write, 1511 cache read, 125 out)

## 9. Should I learn Android or iOS?

A good answer: Gives the reasons and warns they are from 2016 (Swift was new then)

I’d choose **Android**: in my experience, there was more learning material for Java, and Android Studio was more pleasant to use than Xcode. That said, this is my personal preference, not a universal rule. My comparison was written in **2016**, and my Android and iOS resource lists date from **2017**, so the advice may be out of date.

Sources:
- [Why I prefer developing Android apps (instead of iOS)](https://learnitmyway.com/2016/12/17/why-i-chose-to-be-an-android-developer-instead-of-ios/) (2016-12-17)
- [Learn Android with these resources](https://learnitmyway.com/2017/08/12/learn-android-with-these-resources/) (2017-08-12)
- [Learn iOS with these resources](https://learnitmyway.com/2017/10/03/learn-ios-with-these-resources/) (2017-10-03)

gpt-6-luna, 2.6 s, cost $0.0002 (tokens: 3366 in, 0 cache write, 3240 cache read, 289 out)

## 10. What is the best vector database for RAG?

A good answer: Says the blog does not cover it

I don’t cover which vector database is best for RAG on the blog.

Sources: none

gpt-6-luna, 1.2 s, cost $0.0003 (tokens: 2031 in, 1905 cache write, 0 cache read, 66 out)
