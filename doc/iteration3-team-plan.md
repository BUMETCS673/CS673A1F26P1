# Iteration 3 Team Plan

**Boston Events Planner · BU MET CS673**

For the demo, ask the model-assisted Chatbot for an event, save it to My Plans, then open FV-100 private chat from Friends to coordinate with a friend.

Start each workstream on its own branch from `main`. Test independently with mocks or stubs. Push the branch and open a PR by **Monday, Dec 7 at 7:00 p.m. ET**. Draft PRs are fine.

| Team member | Starting point | Iteration 3 work | Integration dependency | Acceptance | Deliverable |
| --- | --- | --- | --- | --- | --- |
| Junshuo Huang | Friends UI merged | Build the **Message** entry point and frontend API connection with mocks. Lead the demo. | Connect Jibek's UI and Daniel's API. | Message opens the correct chat. Existing Friends actions still work. | Frontend integration PR and demo script |
| Jibek Kelgenbaeva | FV-100 owner | Build the private chat UI with mock messages, history, send failures, and a mobile layout. | Connect to the real API. | Both users can send and receive. History survives reload. Failed sends can be retried. | Chat UI PR and QA evidence |
| Daniel Winnie | FastAPI and CI in place | Own the chat backend design and API. Use stub storage and permissions. Review Ryan's PR. | Wire in Yuchen's storage and Ji's checks. | Opening, loading history, and sending work. Retrying the same send stores one message. | Backend PR and integrated build |
| Yuchen Xu | Follow storage merged | Implement the migration and message storage. Test directly in PostgreSQL. | Connect storage to Daniel's service. | Each pair has one conversation. Existing data survives the upgrade. | Migration and storage PR and release package |
| Ji Wu | Sessions and follows available | Implement chat permissions with stub lookups. Prepare a three-account regression test. | Attach permission checks to Daniel's API. | Mutual friends can send. A third account cannot list, read, or send to their chat. | [Permission integration notes](FV-100-chat-permissions.md) and regression tests |
| Ryan Chiu | Rule-based Chatbot works | Integrate one model for requests the existing parser cannot handle. Start with mock responses and verify API access early. | Private chat and the model work can proceed in parallel. Daniel reviews the PR. | A real model call turns a full question into filters that return a saveable catalog event. A failed call triggers the existing clarification. | Chatbot PR and real API test result |

Ji Wu's FV-100 review branch is `codex/FV-100-chat-permissions`.

## Integration and delivery (Eastern time)

- **At kickoff** — Agree on the API for opening a chat, listing conversations, loading history, and sending messages. Reuse the same `client_message_id` for retries. Ryan checks model API access in parallel.
- **Monday, Dec 7 at noon** — Check the API contract and connect any private-chat branches that are ready. Run the three-account checks and verify the live model call with the demo question as soon as each is available.
- **Monday, Dec 7 by 7:00 p.m.** — Push every branch and open a pull request. A draft is fine. Connect the remaining work that evening and rerun the three-account and demo-question checks on the integrated build.
- **Tuesday, Dec 8 by 3:00 p.m.** — Freeze the demo build, run the Docker smoke test, and rehearse the flows that passed acceptance. Demo the features that work by the freeze.
- **Tuesday, Dec 8 at 6:00 p.m.** — Final presentation.
- **After the presentation** — Finish remaining fixes, rerun CI and relevant acceptance tests, then package and submit code and documents by the Blackboard deadline.

| AI tool | Assistance | Team input |
| --- | --- | --- |
| OpenAI Codex | Recorded the plan and aligned the noon checkpoint with the 7 p.m. branch deadline. | Ji Wu provided the work assignments, acceptance criteria, and schedule. |
