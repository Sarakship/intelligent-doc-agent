import json

from app.services.clarification import assess_request

from .fixtures import DocumentApiTestCase, reply, tool_call


class ChatClarificationTests(DocumentApiTestCase):
    def ask(self, question):
        response = self.client.post("/api/chat", json={"question": question})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["answer"]

    def test_incomplete_compare_prompt_asks_before_calling_gemini(self):
        # A request with no documents or comparison goal cannot run tools.
        answer = self.ask("Can you compare?")
        self.assertTrue(answer["needs_clarification"])
        self.assertTrue(answer["text"].startswith("Which documents should I compare"))
        self.assertEqual((answer["findings"], answer["sources"], answer["tools"]), ([], [], []))
        self.assess.assert_not_called()
        self.generate.assert_not_called()

    def test_policy_reference_asks_when_several_policies_match(self):
        # The app cannot pick one company policy by relying on upload order.
        self.save("d" * 32, "Travel-Policy.pdf", "business_policy", {"policy_name": "Travel policy"}, "Travel policy.")
        answer = self.ask("What does the policy require?")
        self.assertTrue(answer["needs_clarification"])
        self.assertIn("Which policy do you mean?", answer["text"])
        self.assertIn("Travel-Policy.pdf", answer["text"])
        self.assertEqual(answer["tools"], [])
        self.generate.assert_not_called()

    def test_unclear_goal_waits_for_the_reply_before_running_tools(self):
        # A valid invoice ID does not tell the assistant which question to answer.
        self.assess.side_effect = assess_request
        question = "What should I do about INV-101?"
        self.generate.side_effect = [
            reply(json.dumps({"decision": "clarify", "question": "Which aspect of INV-101 should I check?"})),
            reply(json.dumps({"decision": "proceed", "question": "Check INV-101 against its contract payment terms."})),
            tool_call("validate_documents", "INV-101"),
            reply("INV-101 says Net 45, and its contract says Net 30. [1] [2]"),
        ]
        answer = self.ask(question)
        self.assertTrue(answer["needs_clarification"])
        self.assertEqual(answer["text"], "Which aspect of INV-101 should I check?")
        self.assertEqual(answer["findings"], [])
        self.assertEqual(self.generate.call_count, 1)

        answer = self.ask("The payment terms")
        self.assertFalse(answer["needs_clarification"])
        self.assertEqual(answer["tools"], ["validate_documents"])
        self.assertIn("Net 45", answer["text"])
        routing_context = json.loads(self.generate.call_args_list[1].kwargs["contents"])
        self.assertEqual(routing_context["recent_turns"][0]["question"], question)
        self.assertTrue(routing_context["recent_turns"][0]["needs_clarification"])
        tool_context = json.loads(self.generate.call_args_list[2].kwargs["contents"][0].parts[0].text)
        self.assertEqual(tool_context["resolved_request"], "Check INV-101 against its contract payment terms.")

    def test_invalid_assessment_asks_instead_of_running_tools(self):
        # A malformed routing response fails closed even if another model response is available.
        self.assess.side_effect = assess_request
        self.generate.side_effect = [reply("Probably the latest one."), tool_call("validate_documents", "INV-101")]
        answer = self.ask("Is it all in order?")
        self.assertTrue(answer["needs_clarification"])
        self.assertEqual(answer["tools"], [])
        self.assertEqual(self.generate.call_count, 1)

    def test_party_reply_limits_lookup_to_matching_records_with_citations(self):
        from app.services.clarification import RequestAssessment
        self.save("e" * 32, "Agreement.pdf", "contract", {
            "customer": "Meadow Works", "payment_terms": "Net 60",
        }, "Meadow Works pays in 60 days.")
        self.assess.side_effect = None
        self.assess.return_value = RequestAssessment(decision="clarify", question="Which customer?")
        self.assertTrue(self.ask("When does this customer pay?")["needs_clarification"])
        self.generate.side_effect = [tool_call("get_metadata", ""), reply("Net 60 [1].")]
        answer = self.ask("Meadow Works")
        self.assertEqual(self.assess.call_count, 1)
        self.assertEqual([(s["number"], s["filename"]) for s in answer["sources"]], [(1, "Agreement.pdf")])
        self.assertIn("Net 60", answer["sources"][0]["excerpt"])
