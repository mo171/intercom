import { BookOpenIcon, MessageCircleIcon, UserRoundIcon } from "lucide-react";
import { Dusk } from "@/components/landing/dusk";
import {
  Item,
  ItemContent,
  ItemDescription,
  ItemMedia,
  ItemTitle,
} from "@/components/ui/item";
import { DataTable, LinkCards, List, Note, Step, Steps } from "../blocks";
import type { Doc } from "../types";

const parts = [
  {
    icon: MessageCircleIcon,
    title: "A visitor asks",
    description: "In the chat widget on your website.",
  },
  {
    icon: BookOpenIcon,
    title: "The agent answers",
    description: "Only from the documents you gave it.",
  },
  {
    icon: UserRoundIcon,
    title: "Your team steps in",
    description: "When the agent isn't sure, or whenever you like.",
  },
];

function Overview() {
  return (
    <div className="relative isolate overflow-hidden rounded-2xl bg-black p-4 pt-28 ring-1 ring-foreground/10 sm:p-6 sm:pt-40">
      <Dusk className="-z-10 object-top" />
      <ol className="grid gap-2.5 sm:grid-cols-3 sm:gap-3">
        {parts.map(({ icon: Icon, title, description }) => (
          <li key={title}>
            <Item
              variant="outline"
              className="h-full flex-nowrap items-start rounded-xl border-transparent bg-background p-3.5 shadow-window sm:flex-col sm:gap-4"
            >
              <ItemMedia variant="icon">
                <Icon aria-hidden />
              </ItemMedia>
              <ItemContent>
                <ItemTitle>{title}</ItemTitle>
                <ItemDescription className="line-clamp-none">
                  {description}
                </ItemDescription>
              </ItemContent>
            </Item>
          </li>
        ))}
      </ol>
    </div>
  );
}

export const introduction: Doc = {
  slug: "",
  title: "Introduction",
  description:
    "MovinDesk puts a chat on your website. An AI agent answers from your own documents, and hands the conversation to your team when it isn't sure.",
  intro: [<Overview key="overview" />],
  sections: [
    {
      id: "what-it-is",
      title: "What MovinDesk is",
      body: [
        "Most support questions have been answered before. The answer is in a returns policy, a setup guide or a price list that your visitor hasn't found. MovinDesk reads those documents and answers from them, day and night.",
        "What makes it different is what it does when the answer **isn't** there. It doesn't guess. It says so, and brings in a person from your team, who picks up the same conversation with everything that was said.",
        "It has three parts:",
        <DataTable
          key="parts"
          head={["Part", "Who uses it", "What it's for"]}
          rows={[
            [
              "The widget",
              "Visitors to your website",
              "Asking questions in a chat bubble in the corner of the page.",
            ],
            [
              "The agent",
              "Nobody, it runs on its own",
              "Answering from your knowledge base, and handing off when it can't.",
            ],
            [
              "The dashboard",
              "You and your team",
              "Adding documents, styling the widget, and replying to people.",
            ],
          ]}
        />,
      ],
    },
    {
      id: "what-you-need",
      title: "What you need",
      body: [
        <List
          key="needs"
          items={[
            "**A website you can edit**, so you can paste one small piece of code. [See the guide for your platform](/docs/platforms).",
            "**Something to teach the agent.** One good FAQ page is enough to start.",
            "**An email address** to sign up with. The Free plan needs no card.",
          ]}
        />,
        <Note key="no-key" title="You don't need an API key">
          There&apos;s no key to create, copy or keep secret. Your website is
          linked by a workspace ID and a list of allowed domains. [Here&apos;s
          how that works](/docs/how-linking-works).
        </Note>,
      ],
    },
    {
      id: "where-to-go-next",
      title: "Where to go next",
      body: [
        <LinkCards
          key="next"
          links={[
            {
              title: "Quickstart",
              description: "Go from sign-up to a working chat on your website.",
              href: "/docs/quickstart",
            },
            {
              title: "Install the widget",
              description: "The snippet, where it goes, and how to check it.",
              href: "/docs/install",
            },
            {
              title: "How the agent decides",
              description: "What happens to every message a visitor sends.",
              href: "/docs/agent",
            },
            {
              title: "Why MovinDesk",
              description:
                "How it compares with other ways of doing this, and when to pick one of those.",
              href: "/docs/why",
            },
          ]}
        />,
      ],
    },
  ],
};

export const quickstart: Doc = {
  slug: "quickstart",
  title: "Quickstart",
  description:
    "Five steps from sign-up to a chat on your website that answers questions.",
  intro: [
    <Steps key="steps">
      <Step title="Create your workspace">
        {[
          "[Sign up](/auth/sign-up) with your email or Google, then enter your business name. That creates your **workspace**, the home for your documents, conversations and team.",
          "Joining a teammate's workspace? Sign in with the email address they invited, and you'll land in it directly.",
        ]}
      </Step>
      <Step title="Add your first source">
        {[
          "Open **Knowledge base** and drop in a PDF, Markdown or text file, or paste some text. Start with the document that answers the question you're most tired of.",
          "Wait for its status to say **Ready**. The agent is off until at least one source is ready.",
        ]}
      </Step>
      <Step title="Allow your website">
        {[
          "Open **Home**, find **Allowed domains**, and add your website's address, for example `example.com`. The widget refuses to load anywhere else.",
          "If your site also opens at `www.example.com`, add that too. Each one counts separately.",
        ]}
      </Step>
      <Step title="Paste the snippet">
        {[
          "Further down **Home** is **Install**, with a small piece of code that's already filled in for your workspace. Copy it and paste it before the closing `</body>` tag of your website.",
          "Not sure where that is? There are guides for [WordPress, Shopify, Webflow, Next.js and more](/docs/platforms).",
        ]}
      </Step>
      <Step title="Ask it something">
        {[
          "Open your website. A chat bubble appears in the corner. Ask a question your document answers, then one it doesn't.",
          "Keep **Inbox** open in another tab and you'll see both arrive: the first answered, the second waiting for you.",
        ]}
      </Step>
    </Steps>,
  ],
  sections: [
    {
      id: "try-these-three",
      title: "Three messages worth trying",
      body: [
        "These show the agent's three behaviors, using a shop's returns policy as the only source:",
        <DataTable
          key="try"
          head={["Send this", "What should happen"]}
          rows={[
            [
              "How long do I have to return something?",
              "It answers, and your inbox shows which source it used.",
            ],
            [
              "Write me a poem about the sea.",
              "It politely declines, because that isn't about your business.",
            ],
            [
              "Do you ship to Iceland?",
              "The returns policy doesn't say, so it brings in a person.",
            ],
          ]}
        />,
      ],
    },
    {
      id: "nothing-showed-up",
      title: "Nothing showed up?",
      body: [
        "It's almost always the domain: a missing `www`, or a different address from the one you added. [Troubleshooting](/docs/troubleshooting) goes through each cause in order.",
      ],
    },
  ],
};
