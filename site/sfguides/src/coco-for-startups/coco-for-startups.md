author: Luke Hartzell
id: coco-for-startups
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/snowflake-feature/build
language: en
summary: Individuals at selected Snowflake Startups can apply for 12 months of Snowflake CoCo at no charge. See what's included, who can apply, and how to set up CoCo and start building.
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues


# CoCo for Startups
<!-- ------------------------ -->
## Overview

![CoCo for Startups](assets/hero.png)

**Invite only: your startup must be selected by the Snowflake Startup team before you can apply.**

The Snowflake Startup team selects startups for a special CoCo offer: **12 months of Snowflake CoCo at no charge** for up to two individuals from each selected startup. If your startup hasn't been selected, you can't apply. CoCo is an AI coding partner that understands Snowflake and Streamlit. It plans the work, writes the code, runs it, and checks the result.

Ready? **[Apply for CoCo for Startups](https://docs.google.com/forms/d/1W5OKE8bJFpQJR1ZZhh9zgBzF_pJ78EDvM62ih6EFOVg/viewform)**, or read on for what's included and who qualifies.

This page has two parts:

- **The program.** What you get, who can apply, and how to apply.
- **The guide.** How to set up CoCo, make your monthly usage last, and start building.

> **Note:** This is an individual offer, not a company or team subscription. Each approved participant gets their own subscription, which can't be shared, transferred, or used on behalf of a company, organization, or other third party.

### Prerequisites

- Your startup has already been selected for this offer by the Snowflake Startup team
- A computer running macOS, Linux, or Windows

### What You'll Learn

- What the program includes and who can apply
- How to install CoCo and connect it to your account
- How to make your monthly usage last all month
- Which CoCo skills help startup builders prototype faster

### What You'll Build

- A working Streamlit app or a first analysis of sample data, built with CoCo

<!-- ------------------------ -->
## What You Get

Each approved participant gets the complete CoCo subscription for 12 months.

| What you get | Details |
| --- | --- |
| Subscription | 12 months of CoCo at no charge, for each approved individual |
| Usage | Inference and compute are included during the promotional period |
| Models | All leading model families in one place: Claude, OpenAI GPT, Gemini, and Grok |
| Payment | No payment method required to enroll |

![What CoCo does for startups](assets/offer.png)

<!-- ------------------------ -->
## Who Can Apply

This offer is only for individuals at Snowflake Startups recommended by the Snowflake Startup team. Up to two individuals from each selected startup may apply. A startup's selection doesn't make the company eligible for a subscription: each person applies on their own, and each application is reviewed separately.

![Who can apply](assets/eligibility.png)

You can apply if all of these are true:

- **Your startup was founded in the last 10 years.**
- **Your startup is pre-Series B.** If it has raised funding, its most recent round was in the last 12 months.
- **You're at least 18 years old.**
- **You live in, and will use CoCo in, a country where Snowflake trial accounts are available.**
- **You don't already have a program subscription.** It's one subscription per person.

Snowflake verifies your startup's URL and status as part of the review. All applications are subject to approval and the terms in the application form.

<!-- ------------------------ -->
## How to Apply

![How the application works](assets/how-it-works.png)

1. **Apply individually.** Fill out the [Free CoCo for Startups application](https://docs.google.com/forms/d/1W5OKE8bJFpQJR1ZZhh9zgBzF_pJ78EDvM62ih6EFOVg/viewform) with your own name and email.
2. **Get reviewed.** Snowflake verifies your startup's URL and status and reviews your eligibility. Most applicants hear back within a few days.
3. **Get your link.** If you're approved, you get your own personal sign-up link.
4. **Start using CoCo.** Complete sign-up to begin your 12-month promotional period, then follow the guide in the next sections.

> **Note:** Spots are limited, and approvals are first come, first served.

<!-- ------------------------ -->
## Set Up Your Account

Open your personal sign-up link. It creates a Snowflake account with your CoCo subscription already attached. You don't need a payment method, and you don't need an existing Snowflake account.

> **Note:** Your sign-up link is personal. Don't forward it. The second person from your startup should apply on their own.

After you sign up, keep your **account identifier** and **username** from your welcome email. You need them to connect CoCo.

<!-- ------------------------ -->
## Install CoCo

You can use CoCo from your terminal with CoCo CLI, or as a desktop app with CoCo Desktop. Both draw on the same subscription.

### CoCo CLI

On macOS, Linux, or WSL, run:

```bash
curl -LsS https://ai.snowflake.com/static/cc-scripts/install.sh | sh
```

On Windows, run this in PowerShell:

```powershell
irm https://ai.snowflake.com/static/cc-scripts/install.ps1 | iex
```

Then start CoCo:

```bash
cortex
```

A setup wizard asks you to pick or create a connection. Choose **More options** to create a new connection, then enter your account identifier and username.

> **Tip:** If the install command fails because of custom options in your curl config file, add the -q flag so curl ignores that file:

```bash
curl -qLsS https://ai.snowflake.com/static/cc-scripts/install.sh | sh
```

### CoCo Desktop

To use the desktop app instead, follow [Get Started with Snowflake CoCo Desktop](https://www.snowflake.com/en/developers/guides/getting-started-with-coco-desktop/). On first launch, it walks you through connecting to your account.

### Check that it works

Ask CoCo your first question:

```text
What can I do with CoCo?
```

<!-- ------------------------ -->
## Make Your Usage Last

Your usage allowance is **monthly**, and there is no daily cap. That gives you freedom, but it also means one open-ended task can use most of a month. Builders who scope their work get the whole month out of the same allowance.

![Make your usage last](assets/make-it-last.png)

If you use your whole allowance, your account is paused until the allowance resets at the start of your next billing month.

### Start with Auto Efficient

Auto Efficient routes each step of a task to a model based on how hard the step is. Routine steps use lower-cost models, and harder steps can use more capable models. To switch models in CoCo CLI, run:

```text
/model
```

You can also pick a specific model when a task needs it. For how each option is billed, see [Auto Efficient billing](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code).

### Ask for a plan first

End your request with "Plan first." CoCo lists the steps before it runs them. Cut any step you don't need, then approve the plan.

### Point at files, not folders

Type @ and a file name to point CoCo at the files that matter, instead of asking it to read a whole repository:

```text
@app.py add a date filter to the signups chart
```

### Sample big data

Before you ask CoCo to analyze a large dataset, ask it to work on a sample first.

> **Note:** Avoid running CoCo with all permissions and no plan on a broad task, such as "scan every file and fix everything." Early program members found that pattern used up their allowance in a day or two.

<!-- ------------------------ -->
## Build Something

Each of these prompts is small enough to finish in one session. They use sample data, so you can try them right after sign-up.

![First prompts](assets/first-prompts.png)

### Prototype a data app

```text
Plan, then create sample signup data in a new table and build a Streamlit in Snowflake app that charts weekly signups.
```

CoCo creates the data, writes a plain Python Streamlit app, runs it, and checks the numbers.

### Write and test code

```text
Write a Python function that parses CSV event logs, then write tests for its edge cases and run them.
```

CoCo writes the function, explains its choices, and writes tests that run.

### Analyze a sample

```text
Load a sample of @exports/orders.parquet and summarize which customers ordered less this month than last.
```

CoCo works on a sample first, so the analysis stays fast and uses less of your allowance.

> **Note:** Your subscription is for your individual use. The program terms don't allow using it on behalf of a company, organization, or other third party.

<!-- ------------------------ -->
## Skills for Startup Builders

CoCo skills are packaged workflows for common Snowflake tasks. CoCo loads the right skill when your request matches it, or you can call one by name. Availability can vary by surface and version, so browse the skills in your CoCo surface before you try them. See [CoCo CLI bundled skills](https://docs.snowflake.com/en/user-guide/cortex-code/bundled-skills) for the full list.

| Skill | What it helps you do | Learn more |
| --- | --- | --- |
| **developing-with-streamlit-in-snowflake** | Build a data app, connect it to Snowflake data, and add filters and charts | [Streamlit in Snowflake](https://docs.snowflake.com/en/developer-guide/streamlit/getting-started/overview) |
| **sql-author** | Write or fix SQL grounded in your real tables and columns | [Bundled skills](https://docs.snowflake.com/en/user-guide/cortex-code/bundled-skills) |
| **agent-studio** | Build a Cortex Agent grounded in your data, with Cortex Analyst and Cortex Search tools | [Cortex Agents tutorials](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-tutorials) |
| **search-optimization** | Build a searchable document corpus and prototype document Q&A | [Cortex Search tutorial](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-search/tutorials/cortex-search-tutorial-1-search) |
| **snowflake-apps** | Scaffold, test, and deploy an app on Snowflake App Runtime | [Snowflake App Runtime](https://docs.snowflake.com/en/developer-guide/snowflake-app-runtime/about-snowflake-app-runtime) |
| **deploy-to-spcs** | Package a container image and deploy it to Snowpark Container Services | [Bundled skills](https://docs.snowflake.com/en/user-guide/cortex-code/bundled-skills) |
| **data-cleanrooms** | Set up privacy-preserving collaborations and audience-overlap analysis | [Data Clean Rooms](https://docs.snowflake.com/en/user-guide/cleanrooms/introduction) |
| **marketplace-search** | Find data products and apps on Snowflake Marketplace before you build | [About listings](https://docs.snowflake.com/en/collaboration/collaboration-listings-about) |
| **marketplace-provider** | Create, price, and submit a Marketplace listing | [Provider workflows](https://docs.snowflake.com/en/collaboration/provider-listings-workflows) |
| **data-sharing** | Create Secure Data Shares and listings from your data | [Secure Data Sharing](https://docs.snowflake.com/en/user-guide/data-sharing-intro) |
| **ai-data-share** | Make a listing AI-ready with a semantic view and a Cortex Agent | [Cortex Agents for Marketplace data](https://www.snowflake.com/en/developers/guides/creating-cortex-agents-for-marketplace-data-providers/) |

For more, see [Skills in CoCo Desktop](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code-desktop/skills), the [Cortex AI functions with Ibis guide](https://www.snowflake.com/en/developers/guides/cortex-inference-ibis-integration-skills/), and the community-contributed [Snowflake-Labs CoCo skills](https://github.com/Snowflake-Labs/coco-skills). Review each community skill before you install it.

<!-- ------------------------ -->
## FAQ

**What does it cost?**
Nothing for 12 months. No payment method is required to enroll.

**What happens after 12 months?**
Your subscription is paused. It won't automatically convert to a paid subscription. To keep using CoCo, add a payment method. Continued use is billed at Snowflake's then-current rates.

**Can I cancel?**
Yes, at any time during the 12-month promotional period. If you cancel, you can't apply for this offer again.

**Is there a daily cap?**
No. Your allowance is monthly. If you use all of it, your account is paused until the allowance resets at the start of your next billing month.

**Can I share this with friends or teammates?**
No. Up to two individuals from each selected startup may apply, and each person applies separately. An approved subscription is personal and can't be shared, transferred, or used on behalf of a company or another person.

**What can I build with CoCo?**
CoCo is a general-purpose coding agent that helps you plan, write, and debug code across a wide range of projects. It's especially useful for data work: writing SQL, building Streamlit and Snowflake apps, and troubleshooting deployments. Your use must follow the application terms, including the restriction on using the subscription on behalf of a company, organization, or other third party.

**Why this offer?**
We want individuals at selected Snowflake Startups to try CoCo firsthand. The Startup team's recommendation identifies the startups whose individuals may apply. The subscription itself is for each approved person's individual use, not a company or team license.

<!-- ------------------------ -->
## Program Terms

The full terms are in the [application form](https://docs.google.com/forms/d/1W5OKE8bJFpQJR1ZZhh9zgBzF_pJ78EDvM62ih6EFOVg/viewform). Read them before you apply. In short:

- The offer is for individuals at Snowflake Startups recommended by the Snowflake Startup team, with up to two applicants per startup.
- Each application is reviewed separately and is subject to eligibility review and approval.
- It's one subscription per person. The subscription is non-transferable and can't be used on behalf of a company, organization, or other third party.
- Spots are limited to a set number of approved participants overall.
- After 12 months the subscription is paused and doesn't convert to paid on its own.
- Your use of CoCo is subject to Snowflake's AI terms and, for some models, the Model and Service Pass-Through Terms.

<!-- ------------------------ -->
## Conclusion And Resources

You learned what CoCo for Startups includes, applied, set up CoCo, and ran your first build. You also know how to keep your monthly usage in check and which skills to try next.

### What You Learned

- What the program includes and who can apply
- How to install CoCo CLI or CoCo Desktop and connect it to your account
- How Auto Efficient, plans, and @ file references make your usage last
- Which CoCo skills help startup builders prototype faster

### Related Resources

- [Free CoCo for Startups application](https://docs.google.com/forms/d/1W5OKE8bJFpQJR1ZZhh9zgBzF_pJ78EDvM62ih6EFOVg/viewform)
- [CoCo overview](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code)
- [Get Started with Snowflake CoCo CLI](https://www.snowflake.com/en/developers/guides/getting-started-with-coco-cli/)
- [Get Started with Snowflake CoCo Desktop](https://www.snowflake.com/en/developers/guides/getting-started-with-coco-desktop/)
- [CoCo CLI bundled skills](https://docs.snowflake.com/en/user-guide/cortex-code/bundled-skills)
