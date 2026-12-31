import { MessageCircleQuestionIcon } from "lucide-react";
import { SettingsSection } from "@/components/dashboard/settings-section";

/** What the agent offers visitors to ask, written from the sources. */
export function SuggestedQuestions({
  questions,
}: {
  questions: readonly string[];
}) {
  return (
    <SettingsSection
      title="Suggested questions"
      description="Visitors can tap these when they open the chat. The agent writes them from your sources."
    >
      {questions.length > 0 ? (
        <ul className="divide-y">
          {questions.map((question) => (
            <li
              key={question}
              className="flex items-start gap-3 px-4 py-3 text-sm/snug"
            >
              <MessageCircleQuestionIcon
                className="mt-px size-4 shrink-0 text-muted-foreground"
                aria-hidden
              />
              {question}
            </li>
          ))}
        </ul>
      ) : (
        <p className="p-4 text-sm text-muted-foreground">
          They show up here once a source is ready.
        </p>
      )}
    </SettingsSection>
  );
}
