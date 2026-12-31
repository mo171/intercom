import {
  DatabaseIcon,
  LayoutDashboardIcon,
  type LucideIcon,
  MessageCircleIcon,
  RadioTowerIcon,
  ServerIcon,
  SparklesIcon,
  TimerIcon,
} from "lucide-react";
import {
  Item,
  ItemContent,
  ItemDescription,
  ItemMedia,
  ItemTitle,
} from "@/components/ui/item";
import { Separator } from "@/components/ui/separator";
import { DataTable, LinkCards, List, Step, Steps } from "../blocks";
import type { Doc } from "../types";

type Part = { icon: LucideIcon; title: string; description: string };

const layers: { title: string; parts: Part[] }[] = [
  {
    title: "What people see",
    parts: [
      {
        icon: MessageCircleIcon,
        title: "Widget",
        description: "Runs in its own frame on your website.",
      },
      {
        icon: LayoutDashboardIcon,
        title: "Dashboard",
        description: "Where your team works.",
      },
    ],
  },
  {
    title: "What makes decisions",
    parts: [
      {
        icon: ServerIcon,
        title: "App server",
        description: "Checks every request, then reads or writes.",
      },
      {
        icon: SparklesIcon,
        title: "Agent",
        description: "Sorts, searches and answers.",
      },
      {
        icon: RadioTowerIcon,
        title: "Live channel",
        description: "Sends new messages to both sides at once.",
      },
    ],
  },
  {
    title: "What remembers",
    parts: [
      {
        icon: DatabaseIcon,
        title: "Database",
        description: "Conversations, sources and the meaning index.",
      },
      {
        icon: TimerIcon,
        title: "Background jobs",
        description: "Read new files, close quiet chats, check usage.",
      },
    ],
  },
];

function SystemMap() {
  return (
    <div className="flex flex-col gap-5 rounded-2xl bg-muted/50 p-4 sm:p-6">
      {layers.map((layer, i) => (
        <div key={layer.title} className="flex flex-col gap-5">
          {i > 0 ? <Separator /> : null}
          <div className="grid gap-3 md:grid-cols-[9rem_minmax(0,1fr)] md:items-center">
            <p className="text-sm text-muted-foreground">{layer.title}</p>
            <ul className="grid gap-2.5 sm:auto-cols-fr sm:grid-flow-col">
              {layer.parts.map(({ icon: Icon, title, description }) => (
                <li key={title}>
                  <Item
                    variant="outline"
                    className="h-full flex-nowrap items-start rounded-xl border-transparent bg-background ring-1 ring-foreground/10 sm:flex-col sm:gap-3"
                  >
                    <ItemMedia variant="icon">
                      <Icon aria-hidden />
                    </ItemMedia>
                    <ItemContent>
                      <ItemTitle>{title}</ItemTitle>
                      <ItemDescription className="line-clamp-none text-[13px]">
                        {description}
                      </ItemDescription>
                    </ItemContent>
                  </Item>
                </li>
              ))}
            </ul>
          </div>
        </div>
      ))}
    </div>
  );
}

export const architecture: Doc = {
  slug: "architecture",
  title: "Architecture",
  description:
    "The parts of MovinDesk, how a message travels through them, and the choices behind it.",
  intro: [<SystemMap key="map" />],
  sections: [
    {
      id: "one-message",
      title: "One message, start to finish",
      body: [
        <Steps key="steps">
          <Step title="The widget sends it">
            {[
              "Along with the visitor's token. The server checks the token and the domain before anything else.",
            ]}
          </Step>
          <Step title="It's saved, then shared">
            {[
              "The database comes first. Only then does the live channel show the message in your inbox. If the live channel drops, the conversation is still complete when you reload.",
            ]}
          </Step>
          <Step title="The widget gets its reply right away">
            {[
              "“Received” comes back at once. The agent starts working in the background, so a slow answer never freezes the chat.",
            ]}
          </Step>
          <Step title="The agent works through its steps">
            {[
              "It sorts the message, searches, keeps the passages that help, and only then writes. [Each step can stop the next one](/docs/agent).",
            ]}
          </Step>
          <Step title="The answer streams to both sides">
            {[
              "The visitor and your inbox see the words appear together. The finished answer is saved, and counted once.",
            ]}
          </Step>
        </Steps>,
      ],
    },
    {
      id: "design-choices",
      title: "The choices that matter",
      body: [
        <DataTable
          key="choices"
          head={["We chose", "Instead of", "So that"]}
          minWidth="560px"
          rows={[
            [
              "Sorting every message first",
              "Sending everything to the answer model",
              "Off-topic messages never reach your documents.",
            ],
            [
              "Handing off unless all of it is covered",
              "Asking the AI to do its best",
              "A gap in your docs becomes a conversation, not a made-up answer.",
            ],
            [
              "Saving before broadcasting",
              "Treating the live channel as the record",
              "No message disappears when a connection drops.",
            ],
            [
              "A frame for the widget",
              "Adding our code to your page",
              "Your styles can't break the chat, and the chat can't break your page.",
            ],
            [
              "One state per conversation",
              "Letting the agent and people both reply",
              "Visitors never get two answers at once.",
            ],
          ]}
        />,
      ],
    },
    {
      id: "keeping-workspaces-apart",
      title: "Keeping workspaces apart",
      body: [
        "Many businesses share one MovinDesk, so separation is built into how data is read:",
        <List
          key="list"
          items={[
            "**Every read and write names a workspace**, and it always comes from the signed-in session or the visitor's token. A request can't choose another one.",
            "**The agent runs as its own service.** Each request carries a signed pass for one workspace that expires after a minute.",
            "**The database checks it a second time.** The agent's database user only sees rows of the workspace it was called for, even if our code forgot to ask.",
            "**Three checks guard each dashboard action**, in order: who are you, are you allowed to do this, and does your plan include it.",
          ]}
        />,
      ],
    },
  ],
};

export const why: Doc = {
  slug: "why",
  title: "Why MovinDesk",
  description:
    "There are four other common ways to handle questions on a website. Here's how they differ, including when one of them is the better choice.",
  sections: [
    {
      id: "the-real-question",
      title: "The question that matters",
      body: [
        "Any tool can answer an easy question. What separates them is what happens **when the answer isn't known**.",
        "A script loops. A general AI may invent something that sounds right. A plain inbox leaves the visitor waiting. MovinDesk was designed around that moment: it stops, says so, and brings in a person with the whole conversation in front of them.",
      ],
    },
    {
      id: "side-by-side",
      title: "Side by side",
      body: [
        "This compares kinds of tools, not particular products. Individual products vary.",
        <DataTable
          key="compare"
          minWidth="860px"
          highlight={1}
          head={[
            "",
            "MovinDesk",
            "Scripted chatbot",
            "General AI chat",
            "Shared inbox only",
            "Building your own",
          ]}
          rows={[
            [
              "Where answers come from",
              "Only your documents",
              "Replies you wrote in advance",
              "The model's general knowledge, plus what you give it",
              "Your team",
              "Whatever you build",
            ],
            [
              "When it doesn't know",
              "Hands off, with the reason",
              "Repeats the menu",
              "May guess",
              "Doesn't apply",
              "You design it",
            ],
            [
              "Off-topic messages",
              "Declined before any search",
              "Not understood",
              "Often answered",
              "Your team reads them",
              "You design it",
            ],
            [
              "A person can step in",
              "Any time, in the same chat",
              "Sometimes",
              "Often needs another tool",
              "Always",
              "You build the inbox too",
            ],
            [
              "See why it answered",
              "Sources and match scores",
              "Follow the script",
              "Usually not",
              "Doesn't apply",
              "If you log it",
            ],
            [
              "Setup",
              "Documents and one snippet",
              "Write every path",
              "A prompt, then testing",
              "Invite your team",
              "Weeks, plus upkeep",
            ],
          ]}
        />,
      ],
    },
    {
      id: "when-to-choose-something-else",
      title: "When to choose something else",
      body: [
        "MovinDesk does one job. Another tool will suit you better if you need:",
        <DataTable
          key="else"
          head={["If you need", "Look for"]}
          rows={[
            [
              "Email, phone and social messages in one queue",
              "A full helpdesk. MovinDesk only handles chat on your website.",
            ],
            [
              "The AI to check orders or issue refunds",
              "A tool that connects to your store. Our agent only reads documents.",
            ],
            [
              "An API, webhooks or integrations",
              "A platform made to be built on. We don't offer those yet.",
            ],
            [
              "Detailed permissions for a large team",
              "A tool with custom roles. We have two: owner and support.",
            ],
          ]}
        />,
      ],
    },
    {
      id: "try-it",
      title: "See for yourself",
      body: [
        "The quickest way to judge is with your own documents, and the Free plan is enough for that.",
        <LinkCards
          key="links"
          links={[
            {
              title: "Quickstart",
              description: "Set it up and ask it something hard.",
              href: "/docs/quickstart",
            },
            {
              title: "Architecture",
              description: "How it's built, if you want to look closer.",
              href: "/docs/architecture",
            },
          ]}
        />,
      ],
    },
  ],
};
