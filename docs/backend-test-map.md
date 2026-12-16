# Backend test map

[Back to the backend code guide](backend-lld.md). Most tests use FastAPI’s test client with a temporary SQLite database and fake Gemini replies. The smaller rule and schema tests call Python functions directly.

From the project root, use `(cd backend && .venv/bin/python -m unittest discover -v)` to run the suite.

## Shared test setup

### [tests/fixtures.py](../backend/tests/fixtures.py)

| Function or method | What it does |
| --- | --- |
| [`tool_call`](../backend/tests/fixtures.py#L18) | Makes a fake Gemini reply that asks the agent to run a tool. |
| [`reply`](../backend/tests/fixtures.py#L26) | Makes a fake Gemini text reply. |
| [`allow_complete_request`](../backend/tests/fixtures.py#L32) | Tells tests focused on other features to treat the question as complete. |
| [`DocumentApiTestCase.setUp`](../backend/tests/fixtures.py#L41) | Starts a test app with its own temporary database, fake AI responses, and sample invoice, contract, and policy records. |
| [`DocumentApiTestCase.save`](../backend/tests/fixtures.py#L63) | Inserts a single test document with deliberately chosen extracted fields and source text. |

## Chat behavior and history

### [tests/test_chat.py](../backend/tests/test_chat.py)

| Test | What it checks |
| --- | --- |
| [`test_validation_returns_findings_and_sources`](../backend/tests/test_chat.py#L9) | A completed validation request returns the checks, source documents, and tools used. |
| [`test_ambiguous_invoice_question_asks_which_then_uses_the_reply`](../backend/tests/test_chat.py#L27) | Chat asks which invoice to use and waits for the ID before checking it. |
| [`test_validated_findings_supply_the_answer_when_gemini_returns_no_text`](../backend/tests/test_chat.py#L55) | The app can explain completed findings even if Gemini returns an empty final reply. |
| [`test_contract_to_invoice_asks_which_linked_invoice_and_stays_on_topic`](../backend/tests/test_chat.py#L64) | Only invoices linked to the contract are offered, and the result stays focused on the comparison. |
| [`test_scope_excludes_unselected_contract_and_policy`](../backend/tests/test_chat.py#L91) | If an API request names specific documents, tools stay within that set. |
| [`test_failed_provider_does_not_save_partial_turn`](../backend/tests/test_chat.py#L105) | An AI request failure leaves the saved conversation free of incomplete turns. |
| [`test_upstream_quota_outage_and_timeout_get_clear_errors`](../backend/tests/test_chat.py#L111) | Checks that Gemini’s rate limit, outage, and timeout responses reach the user with clear messages and no partial saved turn. |

### [tests/test_chat_clarification.py](../backend/tests/test_chat_clarification.py)

| Function or test | What it does |
| --- | --- |
| [`ChatClarificationTests.ask`](../backend/tests/test_chat_clarification.py#L9) | Sends a question to the chat endpoint and returns the answer after checking that the request succeeded. |
| [`test_incomplete_compare_prompt_asks_before_calling_gemini`](../backend/tests/test_chat_clarification.py#L14) | A bare comparison request gets a follow-up before any Gemini call or document tool. |
| [`test_policy_reference_asks_when_several_policies_match`](../backend/tests/test_chat_clarification.py#L23) | When two policies could apply, the user is asked to choose. |
| [`test_unclear_goal_waits_for_the_reply_before_running_tools`](../backend/tests/test_chat_clarification.py#L33) | Chat waits for the missing detail, sends the original question with the follow-up, and then runs validation. |
| [`test_invalid_assessment_asks_instead_of_running_tools`](../backend/tests/test_chat_clarification.py#L59) | An unclear routing response falls back to asking the user a question. |

### [tests/test_chat_history.py](../backend/tests/test_chat_history.py)

| Test | What it checks |
| --- | --- |
| [`test_saved_turn_loads_after_restart`](../backend/tests/test_chat_history.py#L17) | A saved question and answer can be reopened after the app restarts. |
| [`test_hiding_saved_history_keeps_context`](../backend/tests/test_chat_history.py#L25) | The hide-history endpoint hides saved messages from view and keeps recent context available for a follow-up. |
| [`test_restart_chat_excludes_old_context_after_reopening`](../backend/tests/test_chat_history.py#L40) | Restart clears the chat context after reopening, and new turns can build context again. |
| [`test_migrates_existing_chat_history`](../backend/tests/test_chat_history.py#L58) | A database from the old layout keeps its chat messages after startup updates its tables. |

### [tests/test_library_review.py](../backend/tests/test_library_review.py)

| Test | What it checks |
| --- | --- |
| [`test_summary_includes_all_uploads_and_reports_partial_coverage`](../backend/tests/test_library_review.py#L12) | A library summary includes analyzed files, readable previews, and unreadable uploads in its coverage count. |
| [`test_analysis_uses_rule_findings_only_for_documents_in_scope`](../backend/tests/test_library_review.py#L40) | Review findings and their citations stay within the selected documents. |
| [`test_missing_policy_threshold_does_not_borrow_another_findings_citations`](../backend/tests/test_library_review.py#L58) | A missing approval rule stays uncited while a separate invoice finding keeps its own sources. |
| [`test_assessment_can_route_an_overview_request_with_no_explicit_scope_phrase`](../backend/tests/test_library_review.py#L79) | A natural overview request can be routed to the library review. |
| [`test_contract_requests_use_only_contracts`](../backend/tests/test_library_review.py#L91) | Contract lists, summaries, and ordinary lookups stay within that document type. |
| [`test_missing_information_does_not_report_other_issues`](../backend/tests/test_library_review.py#L110) | A missing-field request reports the requested invoice’s missing fields without including its other findings. |
| [`test_large_library_uses_saved_summaries_without_excluding_files`](../backend/tests/test_library_review.py#L120) | A large library shows saved summaries for all files. |

## Dashboard and documents

### [tests/test_dashboard.py](../backend/tests/test_dashboard.py)

| Test | What it checks |
| --- | --- |
| [`test_dashboard_counts_ready_documents`](../backend/tests/test_dashboard.py#L8) | The dashboard counts uploaded and analyzed documents correctly by category and status. |
| [`test_dashboard_can_show_one_document_with_evidence`](../backend/tests/test_dashboard.py#L18) | Filtering to one contract shows its finding and the correct sources. |
| [`test_dashboard_and_chat_show_the_same_contract_rule`](../backend/tests/test_dashboard.py#L33) | Chat and the dashboard calculate the same approval result. |
| [`test_deleting_policy_removes_its_evidence`](../backend/tests/test_dashboard.py#L42) | Deleting the policy causes the next dashboard request to drop its evidence and mark the check incomplete. |
| [`test_contract_approval_explains_which_policy_to_use`](../backend/tests/test_dashboard.py#L55) | The review message distinguishes several available policies from a policy that has no relevant rule. |
| [`finding`](../backend/tests/test_dashboard.py#L62) | Fetches the contract’s dashboard finding before and after a policy is deleted so the test can compare the results. |
| [`test_invoice_policy_violation_requires_explicit_payment_evidence`](../backend/tests/test_dashboard.py#L72) | An explicit payment statement supports a violation, while conflicting statuses keep the result uncertain. |
| [`test_dashboard_lists_failed_and_unanalyzed_uploads`](../backend/tests/test_dashboard.py#L98) | Unreadable files and files awaiting analysis appear with different review actions. |
| [`test_dashboard_ignores_unrelated_legacy_field_notes`](../backend/tests/test_dashboard.py#L116) | Missing-field notes from another category do not falsely add an older document to review. |

### [tests/test_documents.py](../backend/tests/test_documents.py)

| Test | What it checks |
| --- | --- |
| [`test_upload_keeps_original_available_after_analysis_failure`](../backend/tests/test_documents.py#L10) | The original file and extracted text remain available if Gemini fails after upload. |
| [`test_existing_analysis_is_reused`](../backend/tests/test_documents.py#L27) | Reading an analyzed document reuses its stored analysis without another Gemini call. |
| [`test_reanalysis_replaces_summary_and_cleans_missing_fields`](../backend/tests/test_documents.py#L34) | A successful refresh saves the new result and removes missing notes for populated or unrelated fields. |
| [`test_failed_refresh_keeps_previous_analysis`](../backend/tests/test_documents.py#L54) | An unsuccessful refresh leaves the last good summary available. |

## Schema, selection, storage, search, and validation

### [tests/test_extraction_schema.py](../backend/tests/test_extraction_schema.py)

| Test | What it checks |
| --- | --- |
| [`test_automatic_extraction_supports_fields_from_every_category`](../backend/tests/test_extraction_schema.py#L7) | The Gemini schema includes all supported fields and distinguishes text from numbers. |
| [`test_selected_category_limits_the_schema`](../backend/tests/test_extraction_schema.py#L18) | Reclassifying a document gives Gemini the selected category and its fields. |
| [`test_saved_invoice_uses_the_legacy_total_when_needed`](../backend/tests/test_extraction_schema.py#L27) | An older saved invoice can still use its legacy amount field as the total. |

### [tests/test_invoice_requests.py](../backend/tests/test_invoice_requests.py)

| Function or test | What it does |
| --- | --- |
| [`record`](../backend/tests/test_invoice_requests.py#L7) | Builds a small analyzed document record for tests that need no database. |
| [`InvoiceRequestTests.setUp`](../backend/tests/test_invoice_requests.py#L14) | Prepares one contract, linked invoices, and an unrelated invoice for the selection tests. |
| [`test_contract_question_offers_only_linked_invoices`](../backend/tests/test_invoice_requests.py#L22) | Clarification for one contract offers invoices that reference it. |
| [`test_invoice_reply_preserves_contract_only_intent`](../backend/tests/test_invoice_requests.py#L29) | Replying with an invoice ID keeps the original request focused on the contract comparison. |

### [tests/test_search.py](../backend/tests/test_search.py) and [tests/test_storage.py](../backend/tests/test_storage.py)

| Test | What it checks |
| --- | --- |
| [`test_search_returns_source_and_rejects_unknown_tool`](../backend/tests/test_search.py#L9) | Fixed search vectors lead to the expected citation, and an unknown tool call is rejected. |
| [`fixture_embeddings`](../backend/tests/test_search.py#L13) | Supplies fixed search vectors so the test can predict which document text will match. |
| [`test_application_creates_a_missing_data_directory`](../backend/tests/test_storage.py#L13) | Starting the app with a fresh data path creates the directory and database. |

### [tests/test_validation.py](../backend/tests/test_validation.py)

| Test | What it checks |
| --- | --- |
| [`test_net_days_accepts_document_wording`](../backend/tests/test_validation.py#L8) | Different spellings of Net 30 parse to the same payment period. |
| [`test_amount_rejects_invalid_values`](../backend/tests/test_validation.py#L13) | Invalid, negative, and non-finite amounts produce no number for comparison. |
| [`test_money_evidence_matches_whole_amount`](../backend/tests/test_validation.py#L19) | Amount matching identifies the right source text instead of matching a similar-looking number. |
| [`test_conflicting_payment_statements_do_not_prove_a_violation`](../backend/tests/test_validation.py#L24) | Conflicting payment statements provide too little evidence to prove a policy violation. |
| [`test_explicit_payment_statement_returns_its_source`](../backend/tests/test_validation.py#L29) | The section containing the explicit payment statement is returned as evidence. |
