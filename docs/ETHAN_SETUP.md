# Ethan's setup guide

About 5 minutes, one time. Then see the [team playbook](PLAYBOOK.md).

## 1. Accept the invite

Sam adds you on GitHub. Open the email from GitHub (or https://github.com/notifications) and click **Accept invitation**.

## Using T3 Code

After accepting the invite, open your own clone of `sumba32/portfolio` in T3. Enable Workflows in Labs. Use your own eligible accounts. In the team installer choose **2 (Ethan)**, Claude as builder and Gemini through Antigravity for review. The GitHub bot setup below is separate and optional for T3.

Open **ballastline-team** and enter `review #123` using Sam's actual draft PR number. Send back the findings and commit ID. For a new task, enter the request directly and follow the [team handoff steps](PLAYBOOK.md#t3-code). Never share credentials or your installed workflow file.

## 2. Get Claude Code

1. Download the Claude app from https://claude.ai/download and sign in with your own account.
   (Or use https://claude.ai/code in a browser.)
2. Open the **Code** tab, connect GitHub, and allow **sumba32/portfolio** only.

## 3. Start working

Open the **Code** tab on the portfolio repo and type:

> I'm Ethan. What should I work on?

That's it. Your Claude reads the project guide by itself, knows it's yours, and suggests one of your projects.

## 4. Later, with Sam (optional): the @claude key

Lets anyone type `@claude` on GitHub for small fixes, using your plan.

1. Open a terminal. Windows: press the Windows key, type **PowerShell**, press Enter. Mac: press Cmd + Space, type **Terminal**, press Enter.
2. Paste this, press Enter, and wait until it finishes:
   - Windows: `irm https://claude.ai/install.ps1 | iex`
   - Mac: `curl -fsSL https://claude.ai/install.sh | bash`
3. Open a new terminal window. Type `claude setup-token`, press Enter, and approve in the browser.
4. Copy the long key it shows. Don't text or email it.
5. Sitting with Sam (or on a screen share), paste it into his GitHub: **portfolio** → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**. Name: `CLAUDE_CODE_OAUTH_TOKEN`. Paste, then **Add secret**.
6. Test it: comment `@claude hi` on any issue. It replies within a couple of minutes.

## 5. Phone

- [ ] **GitHub** app: sign in, turn on notifications for **portfolio**.
- [ ] **ntfy** app: subscribe to the topic name Sam texts you.

## Every day

| To | Do |
|---|---|
| Work | Tell your Claude: "I'm Ethan. Work on issue #__." |
| Report a bug or idea | GitHub → **Issues** → **New issue** → pick a form |
| Get a quick fix | Comment on the issue: `@claude please do this` |
| Know when you're needed | You get a ping, and the pull request is labeled `owner-action` |

Your projects are listed in the [playbook](PLAYBOOK.md#ethans-projects).

## Rules

- Never paste a password or key into any chat.
- Practice money only.
- Fees, legal and client emails: decide with Sam first.
