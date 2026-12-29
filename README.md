# Hands-on | Model cascading and performance optimization with Amazon Bedrock

[Português (Brasil)](README.pt-BR.md) · **ParcelMind** · AIP-C01 · Skill 2.2.3

A team choosing a model for a high-volume API has two budgets to think about. One is the price of inference. The other is how long customers will wait. When is a second model call worth both?

## Meet ParcelMind’s ticket classifier

ParcelMind is a fictional delivery company. Its ticket classifier reads customer messages and identifies which teams need to respond.

“My package hasn’t arrived, and you charged me twice.” If the classifier sends this ticket only to billing, who will look into the delivery?

We’ll compare Nova Micro, Nova Pro and a cascade that checks Micro’s answer before calling Pro. Follow ticket 07 through three acceptance thresholds to see which setting catches both issues.

#### Explore the project

📂 **bedrock-model-cascading-lab/**<br>
├─ 📄 [`tickets.tsv`](tickets.tsv) — labeled tickets<br>
├─ 📄 [`code/worker.py`](code/worker.py) — applies the cascade<br>
└─ 📄 [`replay.py`](replay.py) — renders recorded results

☁️ **What will we create on AWS?**

Deployment starts with `lab.py deploy`. API Gateway receives tickets. Lambda applies the AppConfig policy and DynamoDB records outcomes. Replay runs locally.

**30–45 minutes.** To explore the [recorded run](sample.json) without AWS, clone the repo as in step 1, run `python3 replay.py` locally and open `replay.html`. Continue at step 5.

## Two-stage inference with Lambda, AppConfig and Amazon Bedrock

![ParcelMind](architecture/flow-en.png)

*The arrows show which service initiates each operation.* · [Editable SVG](architecture/flow-en.svg)
1. **CloudShell** signs each POST with temporary credentials. The client keeps the reference labels out of the prompt.
2. **API Gateway** checks IAM authorization on `POST /classify`. Lambda rejects blank messages and inputs longer than 300 characters.
3. **AppConfig** supplies the threshold. Lambda starts a fresh session for each valid request in this experiment. In production, cache settings and respect the polling interval.
4. **Nova Micro** receives the ticket via [Converse](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html). Lambda evaluates the category and supporting quote.
5. **Nova Pro** gets the original ticket if the first score is below the threshold. Its answer is final, even if invalid. Both single-model baselines bypass escalation.
6. **DynamoDB** stores metadata by Lambda request ID. After each successful write, Lambda logs a summary to **CloudWatch**. The client measures elapsed time and checks the final label.

## Prerequisites
- [ ] Sign in to the [AWS console](https://console.aws.amazon.com/) with a sandbox role. Select **US East (N. Virginia)**. Check access to Nova Micro and Pro v1 in Bedrock → Model catalog and review your invocation quotas.
- [ ] Allow CloudFormation to manage the [stack resources](code/stack.py). Include permission to create and pass the Lambda role, deploy configuration versions, invoke the API and read the table and logs. Check organization policies for `bedrock:InvokeModel`.
- [ ] Standard [CloudShell](https://docs.aws.amazon.com/cloudshell/latest/userguide/getting-started.html) with access to GitHub includes Python, Boto3, Git and the AWS CLI. Use synthetic tickets only.

**Budget · December 2026.** Allow US$1 for a short run in us-east-1 with immediate cleanup. Check [Bedrock](https://aws.amazon.com/bedrock/pricing/), [AppConfig](https://aws.amazon.com/systems-manager/pricing/) and [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/). API, compute, database, dashboard, logs and queries can also incur charges.

## 1. Set the ground rules

Open CloudShell from the console header. Wait for the prompt and read the [tickets](tickets.tsv) before checking how the models did.

```bash
git clone https://github.com/higorbarbosa/bedrock-model-cascading-lab.git
cd bedrock-model-cascading-lab
ls -1
```

Check that the listing includes `tickets.tsv`. If it’s missing, check your directory with `pwd` before continuing.

```bash
cat tickets.tsv
```

![Expected category on the left, synthetic message on the right.](images/aws12.png)

*Expected category on the left, synthetic message on the right.*

REVIEW covers unclear requests and multiple open issues. Ticket 08 mentions customs, but the customer already resolved that issue. What remains is a tracking question.

## 2. Deploy the signed API

Read [lab.py](lab.py) and [the handler](code/worker.py). Deployment creates a uniquely named stack and publishes threshold 80. Keep `run.json` private and in place until cleanup.

```bash
python3 lab.py deploy
python3 lab.py resources
```

![Look for CREATE_COMPLETE on all 14 resources.](images/aws10.png)

*Look for CREATE_COMPLETE on all 14 resources.*

In **CloudFormation → Stacks**, open your `parcelmind-` stack and choose **Outputs**. Use your own identifiers throughout the lab.

![The API, application, environment, profile and deployment strategy belong to this run.](images/aws15.png)

*The API, application, environment, profile and deployment strategy belong to this run.*

Open **API Gateway → APIs → Routes**, select POST /classify and check authorization. NONE could allow unsigned requests to trigger paid inference. In **Lambda → Configuration → General configuration**, check the timeout available for two sequential calls.

![The CLI confirms AWS_IAM, Python 3.13, 512 MB and a 28-second timeout.](images/aws14.png)

*The CLI confirms AWS_IAM, Python 3.13, 512 MB and a 28-second timeout.*

## 3. Check the boundaries and run the benchmark

```bash
python3 lab.py check && python3 lab.py run
```

An unsigned request should return **403**. Signed whitespace should return **400**. Both stop before inference. The client rotates the order of Micro, Pro and Cascade 80 for each ticket. Next it runs only the cascade at 60 and 95.

![Find ticket 07. Micro picks BILLING and Pro picks REVIEW.](images/aws1.png)

*Find ticket 07. Micro picks BILLING and Pro picks REVIEW.*

Open **Systems Manager → AppConfig → Applications**, select the app and the **lab** environment. Check deployment history. The script changes 80 → 60 → 95 immediately. Leave it in control during the test. In production, consider gradual rollout with alarms.

![The three deployments completed without changing the Lambda code.](images/aws17.png)

*The three deployments completed without changing the Lambda code.*

Watch how many times the last block shows two calls. A higher threshold makes it harder for Micro’s first response to pass.

![Version 3 raises the threshold to 95 points.](images/aws5.png)

*Version 3 raises the threshold to 95 points.*

## 4. Reconcile the measurements

```bash
python3 lab.py records
python3 lab.py report
pwd
```

![The small DynamoDB table holds 60 decisions from 73 model calls.](images/aws11.png)

*The small DynamoDB table holds 60 decisions from 73 model calls.*

Open **CloudWatch → Dashboards**, select the stack name and the last hour. Compare the two Logs Insights widgets. Find one request ID in the Lambda log group. The handler timer stops before the database write. The client timer includes the write and network round trip.

![The terminal rounds mean latency to whole milliseconds. The report keeps one decimal place.](images/aws13.png)

*The terminal rounds mean latency to whole milliseconds. The report keeps one decimal place.*

Choose **Actions → Download file** in CloudShell. Paste the path printed by `pwd` followed by `/parcelmind.html`. Open it locally. The report includes the tickets and quotes omitted from the table. If you only want to explore the results, complete step 9 now.

## 5. Read the benchmark

Start on **Benchmark**. Each line represents twelve fresh requests. Accuracy is exact agreement with our reference label. An INVALID response counts as an error.

![Mean latency includes 580.4 ms for Micro and 910.6 ms for Cascade 95.](images/shot1.png)

*Mean latency includes 580.4 ms for Micro and 910.6 ms for Cascade 95.*

Select **USD / 1k**. We used illustrative on-demand USD rates per million tokens of 0.035 input and 0.14 output for Micro, 0.80 and 3.20 for Pro. Sum both stages before averaging over tickets and multiplying by 1,000. The 73 calls add up to about $0.00404 in model tokens. This excludes infrastructure and credits.

![Cascade 95 costs about 28% less in tokens than Pro alone on these inputs.](images/shot2.png)

*Cascade 95 costs about 28% less in tokens than Pro alone on these inputs.*

Switch to **P95 ms**. With twelve observations, the nearest-rank 95th percentile is the largest value. The first request can include a cold start. Repeat with more examples and randomize the order before setting an SLA.

![The slowest Cascade 95 request took 1,447 ms.](images/shot3.png)

*The slowest Cascade 95 request took 1,447 ms.*

Choose **Input**. The second stage reads the original ticket again. A larger model also comes with a different price per token.

![Cascade 95 processed 2,116 input tokens across twelve tickets.](images/shot4.png)

*Cascade 95 processed 2,116 input tokens across twelve tickets.*

Now select **Output**. The first answer is billable even if you discard it. You can see why counting only the final labels would understate the cost.

![Nova Pro alone generated 225 tokens. Cascade 95 generated 421 across both stages.](images/shot5.png)

*Nova Pro alone generated 225 tokens. Cascade 95 generated 421 across both stages.*

Compare **Escalations** with accuracy. At 60 and 80 we got ten correct decisions, yet the latter used three more Pro calls. A direct Pro request is a baseline call and never counts as an escalation.

![One, four and eight tickets reached the second stage at 60, 80 and 95 respectively.](images/shot6.png)

*One, four and eight tickets reached the second stage at 60, 80 and 95 respectively.*

## 6. Inspect the quality gate

Open **Configuration**. A valid answer starts at 100. Deduct 15 for each signal present once or more. An unknown label, missing quote or unusable JSON scores zero. These are heuristic points. A score of 85 does not mean an 85% chance of being right.

![The gate checks quotation, wording, length and a REVIEW label. The report is read-only.](images/shot7.png)

*The gate checks quotation, wording, length and a REVIEW label. The report is read-only.*

Open **Ticket comparison → Ticket 01**. A simple tracking question gives you a control case. Compare its five labels before opening a trace.

![Every policy selected TRACK for the first customer.](images/shot8.png)

*Every policy selected TRACK for the first customer.*

Click **Trace** beside Cascade 60. Compare the quoted phrase to the message above it. The same request ID also appears in DynamoDB.

![A score of 100 clears the gate in one call.](images/shot14.png)

*A score of 100 clears the gate in one call.*

Select ticket 05. It mentions only one issue, but contains more than twelve words. Is length a useful proxy for difficulty?

![Cascade 95 pays for another call and keeps CUSTOMS.](images/shot9.png)

*Cascade 95 pays for another call and keeps CUSTOMS.*

## 7. Investigate disagreements

Return to ticket 07. The customer wants to locate the parcel and dispute a duplicate charge. REVIEW is the only label that sends both issues to a person for triage in our policy.

![Compare BILLING with the reference label REVIEW.](images/shot10.png)

*Compare BILLING with the reference label REVIEW.*

Inspect Cascade 80. The quoted words really occur in the message, yet they cover only the second issue.

![Micro scored 85. The gate accepted the incomplete decision in 472 ms.](images/shot15.png)

*Micro scored 85. The gate accepted the incomplete decision in 472 ms.*

Switch to Cascade 95. The identical first score now falls below the cutoff. Compare the second quote with the first.

![Pro captures both issues and changes the label to REVIEW in a 972 ms request.](images/shot16.png)

*Pro captures both issues and changes the label to REVIEW in a 972 ms request.*

Ticket 08 is a counterexample. Someone mentions customs but explicitly says the problem is resolved.

![All five results agree on the remaining delivery question.](images/shot11.png)

*All five results agree on the remaining delivery question.*

Open Cascade 80 again. The rules deduct points for length and the word “but”. Neither tells us if the first answer was wrong.

![Two calls yield the same TRACK decision.](images/shot17.png)

*Two calls yield the same TRACK decision.*

Ticket 09 combines damage with a duplicate charge. Inspect the two single-model results first.

![Only the last policy produced the expected label on this run.](images/shot12.png)

*Only the last policy produced the expected label on this run.*

Inspect the direct Pro call. A useful-looking quote cannot compensate for an invalid response shape. The lab records this outcome instead of silently retrying.

![The direct Pro response failed validation.](images/shot18.png)

*The direct Pro response failed validation.*

Now compare the second stage at 95. The Pro invocation here is independent. The lower thresholds also escalated this ticket. Different outputs from fresh calls explain why this single result cannot prove that 95 is best.

![Micro produced INVALID, then Pro returned REVIEW.](images/shot19.png)

*Micro produced INVALID, then Pro returned REVIEW.*

## 8. Try short and ambiguous requests

Ticket 11 says only “Please help.” The correct action under our policy is to ask for clarification.

![Even a two-word request can require human review.](images/shot13.png)

*Even a two-word request can require human review.*

Open the Micro baseline. The model inferred a tracking question without any tracking details.

![The evidence check detects a quote absent from the message.](images/shot20.png)

*The evidence check detects a quote absent from the message.*

The next Micro invocation produced REVIEW. In this lab that label is a suggestion for triage. No human queue is connected.

![Cascade 60 accepts REVIEW at 70 points without invoking Pro.](images/shot21.png)

*Cascade 60 accepts REVIEW at 70 points without invoking Pro.*

Compare ticket 12. The customer has already paid and wants an explanation of import tax.

![Two distinct quotes support the same CUSTOMS label.](images/shot22.png)

*Two distinct quotes support the same CUSTOMS label.*

Open **Playground** in the downloaded report. Select ticket 03 and Cascade 80. Replaying a saved row incurs no new inference charges.

![A change of address passes on the first attempt.](images/shot23.png)

*A change of address passes on the first attempt.*

Change to ticket 06 and Cascade 95. Asking for a return label and sending shoes back are parts of one request.

![Both calls chose RETURN. The word “and” triggered an unnecessary escalation.](images/shot24.png)

*Both calls chose RETURN. The word “and” triggered an unnecessary escalation.*

**Optional live mode.** For a separate local run, use Python 3.11+, Git and an [AWS CLI profile](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html) with temporary credentials. Install Boto3 in a virtual environment with `python3 -m pip install -U boto3`. Repeat steps 1–4 locally instead of CloudShell. Run `python3 lab.py serve` and open http://127.0.0.1:8741/ on that computer. Only Playground submits new tickets. Each submit costs up to two invocations and uses the current AppConfig threshold for the cascade. Stop with Ctrl+C. Run `python3 lab.py set 80` to restore 80. Extra submissions affect the table, not the saved benchmark.

## 9. Clean up

From the same folder and AWS session, save your report and run the command below. It checks the stack ID, name and tag before deleting the stack. Skip this step for offline replay.

```bash
python3 lab.py cleanup
```

![CloudFormation confirmed DELETE_COMPLETE for the measured run.](images/aws19.png)

*CloudFormation confirmed DELETE_COMPLETE for the measured run.*

Check the deleted stack in CloudFormation. Remove your local reports and clone when no longer needed. If creation failed, inspect the first failed event. For 403 on signed requests check `execute-api:Invoke`. For 5xx check the Lambda log group, model permissions and AppConfig deployment. Resume with `python3 lab.py run` after fixing the cause. A lost response may leave an extra record.

## Exam tips

**Cascading** evaluates a first result. **Tiering** chooses a model before generation. A request to change a threshold without redeploying code points to AppConfig. For overnight classification without an interactive deadline, evaluate [batch inference](https://docs.aws.amazon.com/bedrock/latest/userguide/batch-inference.html) separately.

## Summary

Ticket 07 justified the extra call. Ticket 06 exposed an unnecessary one. Cascade 95 matched all twelve labels but used eight extra calls and took longer on average than Pro alone. Before adopting it, test a larger, unseen set and measure how often the second model actually repairs a mistake.
