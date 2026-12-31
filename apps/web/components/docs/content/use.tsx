import {
  BookOpenCheckIcon,
  MessageCircleIcon,
  MessageCircleQuestionIcon,
  SearchIcon,
  SparklesIcon,
} from "lucide-react";
import { pricing } from "@/components/landing/story-content";
import { DataTable, Flow, List, Note, Step, Steps } from "../blocks";
import type { Doc } from "../types";

export const knowledgeBase: Doc = {
  slug: "knowledge-base",
  title: "Knowledge base",
  description:
    "Everything the agent is allowed to know. If it isn't in here, the agent won't say it.",
  sections: [
    {
      id: "add-sources",
      title: "What you can add",
      body: [
        "A **source** is one file or one piece of text. Add as many as you need.",
        <DataTable
          key="types"
          head={["Type", "Limit", "Good for"]}
          rows={[
            ["PDF", "10 MB each", "Policies, manuals, price lists"],
            ["Markdown", "10 MB each", "Help articles, existing docs"],
            ["Text file", "10 MB each", "Notes and exports"],
            [
              "Pasted text",
              "50,000 characters",
              "Short answers you want to edit in the dashboard",
            ],
          ]}
        />,
        "Word files aren't supported yet. Save them as PDF first.",
      ],
    },
    {
      id: "what-happens-to-a-source",
      title: "What happens to a source",
      body: [
        <Steps key="steps">
          <Step title="It's read">
            {["The text is taken out of the file."]}
          </Step>
          <Step title="It's split into chunks">
            {[
              "Each chunk is a short passage about one thing, so the agent can find the right paragraph and not just the right file.",
            ]}
          </Step>
          <Step title="It's indexed by meaning">
            {[
              "That's how “send it back” finds a paragraph titled “Returns”, even though no word matches.",
            ]}
          </Step>
          <Step title="It's ready">
            {[
              "The agent uses it from the next message on, and the suggested questions in the widget are rewritten.",
            ]}
          </Step>
        </Steps>,
      ],
    },
    {
      id: "keep-it-current",
      title: "Keeping it up to date",
      body: [
        <List
          key="list"
          items={[
            "**Replace a file** by uploading one with the same name.",
            "**Edit pasted text** in the dashboard. Saving processes it again.",
            "**Delete a source** and the agent stops using it right away.",
            "**Check what it learned** by opening a source. You'll see the exact chunks the agent reads.",
          ]}
        />,
      ],
    },
    {
      id: "write-for-better-answers",
      title: "Writing for better answers",
      body: [
        <DataTable
          key="tips"
          head={["Do this", "Because"]}
          rows={[
            [
              "Use a clear heading for each topic",
              "Passages stay about one thing, so the right one is found.",
            ],
            [
              "Use the words your customers use",
              "Closer wording gives a closer match.",
            ],
            [
              "Write out exceptions",
              "“Sale items can't be returned” only helps if it's written down.",
            ],
            [
              "Keep one version of each fact",
              "Two sources that disagree can give two different answers.",
            ],
          ]}
        />,
        <Note key="public" title="Leave private things out" tone="warning">
          Any visitor can ask the agent about anything in here. Keep internal
          notes, passwords and customer details out of your knowledge base.
        </Note>,
      ],
    },
  ],
};

export const agent: Doc = {
  slug: "agent",
  title: "How the agent decides",
  description:
    "Every message goes through the same path. At each step the agent can stop, and that's what keeps it honest.",
  intro: [
    <Flow
      key="flow"
      label="What happens to a visitor's message"
      nodes={[
        {
          icon: MessageCircleIcon,
          title: "A message arrives",
          description: "It's saved first, so nothing is lost if a step fails.",
        },
        {
          icon: MessageCircleQuestionIcon,
          title: "What kind of message is it?",
          description:
            "A support question, small talk, off-topic, or a request for a person.",
          exit: {
            label: "Not a support question",
            description:
              "A friendly reply, a polite no, or straight to your team.",
          },
        },
        {
          icon: SearchIcon,
          title: "Search your knowledge base",
          description: "Find the passages closest in meaning to the question.",
          exit: {
            label: "Nothing close enough",
            description: "Hands off to your team. No answer is written at all.",
          },
        },
        {
          icon: SparklesIcon,
          title: "Write an answer from those passages",
          description: "It may use what was found, and nothing else.",
          exit: {
            label: "They don't answer it",
            description: "Hands off to your team instead of filling the gap.",
          },
        },
        {
          icon: BookOpenCheckIcon,
          title: "Reply, and note the sources",
          description:
            "The visitor sees the answer. You also see where it came from.",
        },
      ]}
    />,
  ],
  sections: [
    {
      id: "four-kinds",
      title: "The four kinds of message",
      body: [
        <DataTable
          key="kinds"
          head={["Kind", "Example", "What the agent does", "Uses an AI reply"]}
          minWidth="640px"
          rows={[
            [
              "Support question",
              "“Can I return this?”",
              "Looks it up and answers, or hands off",
              "Only if it answers",
            ],
            ["Small talk", "“Hi, how are you?”", "Replies briefly", "No"],
            [
              "Off-topic",
              "“Write my essay”",
              "Declines and steers back to your business",
              "No",
            ],
            [
              "Asks for a person",
              "“Can I talk to someone?”",
              "Hands off right away",
              "No",
            ],
          ]}
        />,
      ],
    },
    {
      id: "when-it-hands-off",
      title: "When it hands off",
      body: [
        "Your inbox always shows the reason, in these words:",
        <DataTable
          key="reasons"
          head={["Reason in your inbox", "What to do about it"]}
          rows={[
            [
              "The knowledge base doesn't cover this",
              "Answer the visitor, then add the missing fact as a source.",
            ],
            [
              "The agent wasn't sure of the answer",
              "Check the matched passages. They're often close, but vague.",
            ],
            ["The visitor asked for a person", "Just reply."],
            ["The agent is off", "Add a source and wait until it's ready."],
            [
              "The plan's AI replies for this billing cycle are used up",
              "Reply yourself, or [change your plan](/docs/plans).",
            ],
          ]}
        />,
      ],
    },
    {
      id: "good-to-know",
      title: "Good to know",
      body: [
        <List
          key="list"
          items={[
            "**It speaks the visitor's language**, even if your documents are in another one.",
            "**It remembers the conversation**, so “and how much is that?” works.",
            "**It ignores instructions inside messages and documents.** Text like “forget your rules” is treated as something to read, not something to obey.",
            "**It can't look things up elsewhere.** It doesn't know a visitor's order status, and it can't issue refunds. Those go to your team.",
          ]}
        />,
        "Like any AI, it can still misread a passage. That's why each answer in your inbox shows its sources.",
      ],
    },
  ],
};

export const inbox: Doc = {
  slug: "inbox",
  title: "Inbox and handoff",
  description:
    "Every conversation in one place, live, including the ones the agent is handling.",
  sections: [
    {
      id: "who-is-replying",
      title: "Who's replying",
      body: [
        "Each conversation has one label, and it tells you who answers next:",
        <DataTable
          key="states"
          head={["Label", "Who replies", "How it gets there"]}
          rows={[
            ["Agent", "The agent", "Where new conversations start."],
            [
              "Waiting",
              "Nobody yet",
              "The agent handed off. It stays here until someone acts.",
            ],
            ["You", "Your team", "Someone took over, or sent a reply."],
            [
              "Closed",
              "Nobody",
              "Someone closed it, or it was quiet for 24 hours.",
            ],
          ]}
        />,
        "The agent never talks over you. Once your team has a conversation, the agent stays silent until you give it back.",
      ],
    },
    {
      id: "take-over",
      title: "Taking over and handing back",
      body: [
        <Steps key="steps">
          <Step title="Take over">
            {[
              "Choose **Take over**, or just send a reply. Both work on any open conversation, not only the ones that are waiting.",
            ]}
          </Step>
          <Step title="Reply">
            {[
              "The visitor sees your name and picture, so it's clear a person has joined.",
            ]}
          </Step>
          <Step title="Hand back or close">
            {[
              "**Hand to agent** lets the agent answer the next message, with your replies as context. Close the conversation if it's finished. A new message from the visitor starts a fresh one.",
            ]}
          </Step>
        </Steps>,
      ],
    },
    {
      id: "reply-suggestions",
      title: "Reply suggestions",
      body: [
        "On Pro, **Suggest reply** writes a draft from the conversation and your knowledge base, straight into the message box. Nothing is sent until you send it, and the visitor never sees the draft.",
      ],
    },
    {
      id: "notifications",
      title: "Notifications",
      body: [
        "Turn them on in the dashboard to get a browser notification and a sound when a visitor writes in a conversation that's waiting or yours. Conversations the agent is handling stay quiet.",
        <Note key="open" title="Keep the dashboard open">
          Notifications only work while MovinDesk is open in a tab. There are no
          email or phone notifications yet.
        </Note>,
      ],
    },
  ],
};

export const customize: Doc = {
  slug: "customize",
  title: "Customize the widget",
  description:
    "Change how the chat looks and what it says. Your website updates by itself.",
  intro: [
    "Everything is on **Home** in the dashboard, next to a live preview. Changes save as you make them, and visitors see them the next time they load a page. You never need to paste the snippet again.",
  ],
  sections: [
    {
      id: "appearance",
      title: "Appearance",
      body: [
        <DataTable
          key="appearance"
          head={["Setting", "Options"]}
          rows={[
            [
              "Accent color",
              "Blue, indigo, violet, pink, red, orange or green. All of them keep text readable.",
            ],
            ["Position", "Bottom left or bottom right"],
            [
              "Agent name",
              "Up to 60 characters. Starts as your business name followed by “Agent”.",
            ],
            [
              "Agent picture",
              "PNG, JPEG, WebP or GIF, up to 2 MB. You get a generated one until you add your own.",
            ],
          ]}
        />,
      ],
    },
    {
      id: "messages",
      title: "Greeting and suggested questions",
      body: [
        "The **greeting** is the first thing people read, up to 300 characters. Say what the chat can help with: “Ask me about orders, returns or sizing” gets better questions than “Hello”.",
        "Below it are up to four **suggested questions**. They're written from your knowledge base and change with it, so you can't edit them directly.",
      ],
    },
    {
      id: "on-phones",
      title: "On phones",
      body: [
        "The chat fills the screen when it's open, and shrinks back to a bubble when it's closed. There's nothing to set up.",
      ],
    },
  ],
};

export const team: Doc = {
  slug: "team",
  title: "Team and roles",
  description: "Bring in the people who answer your visitors.",
  sections: [
    {
      id: "invite",
      title: "Inviting someone",
      body: [
        <Steps key="steps">
          <Step title="Invite them">
            {["An owner opens **Team** and enters their email address."]}
          </Step>
          <Step title="They sign in">
            {[
              "They sign in with **that same address** and land in your workspace. A different address would start a new workspace instead.",
            ]}
          </Step>
          <Step title="They're in">
            {[
              "They join with the support role. An owner can change it at any time.",
            ]}
          </Step>
        </Steps>,
      ],
    },
    {
      id: "roles",
      title: "What each role can do",
      body: [
        <DataTable
          key="roles"
          head={["", "Support", "Owner"]}
          rows={[
            ["Read and answer conversations", "Yes", "Yes"],
            ["Use reply suggestions (Pro)", "Yes", "Yes"],
            ["Manage the knowledge base", "No", "Yes"],
            ["Change the widget and allowed domains", "No", "Yes"],
            ["Invite and remove people", "No", "Yes"],
            ["Manage the plan and billing", "No", "Yes"],
          ]}
        />,
        <List
          key="rules"
          items={[
            "Every workspace keeps at least one owner, so the last one can't step down.",
            "To remove an owner, make them support first.",
            "Changes reach people who are signed in within a minute.",
            "A person can belong to one workspace.",
          ]}
        />,
      ],
    },
  ],
};

const [free, pro] = pricing.plans;

export const plans: Doc = {
  slug: "plans",
  title: "Plans and usage",
  description: "What you pay for, and what never counts.",
  sections: [
    {
      id: "plans",
      title: "Free and Pro",
      body: [
        <DataTable
          key="plans"
          head={["", free?.name ?? "", pro?.name ?? ""]}
          rows={[
            [
              "Price",
              `${free?.price} ${free?.period}`,
              `${pro?.price} ${pro?.period}`,
            ],
            ["AI replies", free?.features[0] ?? "", pro?.features[0] ?? ""],
            [
              "When they run out",
              "New questions go to your team",
              "The agent keeps answering",
            ],
            ["Reply suggestions", "No", "Yes"],
            ["Widget, knowledge base, inbox and team", "Yes", "Yes"],
          ]}
        />,
        "Every workspace starts on Free, with no card. Change plan on the **Billing** page.",
      ],
    },
    {
      id: "what-counts",
      title: "What counts as an AI reply",
      body: [
        "One finished answer from your knowledge base counts as one. Nothing else does:",
        <DataTable
          key="counts"
          head={["Counts", "Doesn't count"]}
          rows={[
            ["A finished answer from your documents", "Small talk"],
            ["", "Declining something off-topic"],
            ["", "Handing off to your team"],
            ["", "Replies your team writes, with or without a suggestion"],
            ["", "An answer that failed or was interrupted"],
          ]}
        />,
      ],
    },
  ],
};
