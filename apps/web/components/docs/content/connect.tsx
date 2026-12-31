import {
  CodeXmlIcon,
  GlobeLockIcon,
  IdCardIcon,
  MessageCircleIcon,
  PanelBottomIcon,
} from "lucide-react";
import { EMBED_SCRIPT_URL, embedSnippet } from "@/lib/widget/embed-snippet";
import {
  Answers,
  DataTable,
  Flow,
  LinkCards,
  List,
  Note,
  Snippet,
  Step,
  Steps,
} from "../blocks";
import type { Doc } from "../types";

const WORKSPACE_ID = "your-workspace-id";
const snippet = embedSnippet(EMBED_SCRIPT_URL, WORKSPACE_ID);
const appOrigin = EMBED_SCRIPT_URL.replace(/\/embed\.js$/, "");

const htmlPage = `<!doctype html>
<html>
  <body>
    <h1>My website</h1>

    <!-- MovinDesk goes last, just before the closing body tag -->
${snippet.replace(/^/gm, "    ")}
  </body>
</html>`;

const nextLayout = `import Script from "next/script";

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        {children}
        <Script
          src="${EMBED_SCRIPT_URL}"
          data-workspace="${WORKSPACE_ID}"
          strategy="afterInteractive"
        />
      </body>
    </html>
  );
}`;

const viteIndex = `<body>
  <div id="root"></div>
  <script type="module" src="/src/main.tsx"></script>

${snippet.replace(/^/gm, "  ")}
</body>`;

const tagManager = `<script>
  var script = document.createElement("script");
  script.src = "${EMBED_SCRIPT_URL}";
  script.async = true;
  script.dataset.workspace = "${WORKSPACE_ID}";
  document.body.appendChild(script);
</script>`;

const csp = `Content-Security-Policy:
  script-src 'self' ${appOrigin};
  frame-src ${appOrigin};`;

export const install: Doc = {
  slug: "install",
  title: "Install the widget",
  description:
    "One snippet, pasted once. It works on any website where you can add your own code.",
  sections: [
    {
      id: "api-key",
      title: "Do I need an API key?",
      body: [
        "**No.** There's no API key anywhere in MovinDesk, so there's nothing to paste, hide or rotate. Two things link your website to your workspace:",
        <DataTable
          key="link"
          head={["", "What it does", "Is it a secret?"]}
          rows={[
            [
              "Workspace ID",
              "Tells the widget **whose** chat to open. It's already in your snippet.",
              "No. Anyone can see it in your page's code, and that's fine.",
            ],
            [
              "Allowed domains",
              "Decides **where** that chat may open. You keep the list in your dashboard.",
              "No, but only an owner can change it.",
            ],
          ]}
        />,
        "Think of the workspace ID as your street address and the allowed domains as the lock on the door. [How linking works](/docs/how-linking-works) explains it step by step.",
      ],
    },
    {
      id: "allow-your-domain",
      title: "1. Allow your domain",
      body: [
        "In the dashboard, open **Home** and find **Allowed domains**. Add the address people see in their browser. You can paste the full address, and only the domain is kept.",
        <DataTable
          key="domains"
          head={["You add", "The widget loads on", "But not on"]}
          rows={[
            [
              "`example.com`",
              "Every page of `example.com`",
              "`www.example.com`",
            ],
            [
              "`www.example.com`",
              "Every page of `www.example.com`",
              "`example.com`",
            ],
            [
              "`help.example.com`",
              "Every page of `help.example.com`",
              "Any other subdomain",
            ],
          ]}
        />,
        "There are no wildcards. Add each address your site uses.",
      ],
    },
    {
      id: "copy-the-snippet",
      title: "2. Copy the snippet",
      body: [
        "On the same page, under **Install**, copy the snippet. Yours has your real workspace ID filled in. It looks like this:",
        <Snippet key="snippet" code={snippet} title="Your snippet" />,
        <DataTable
          key="attributes"
          head={["Part", "What it means"]}
          rows={[
            [
              "`src`",
              "Where the widget's small loader comes from. Don't host your own copy, because you'd miss updates.",
            ],
            ["`data-workspace`", "Your workspace ID. Required."],
            ["`async`", "Lets your page load without waiting for the widget."],
          ]}
        />,
        "Colors, name, greeting and position aren't in the snippet. They live in your dashboard, so you can change them without touching your website again.",
      ],
    },
    {
      id: "paste-it",
      title: "3. Paste it into your website",
      body: [
        "Put it just before the closing `</body>` tag, on every page where the chat should appear. Most websites have one shared layout or footer, so you only paste it once.",
        <Snippet key="page" code={htmlPage} title="index.html" />,
        "Using a website builder or a framework? Follow the [platform guide](/docs/platforms) instead.",
      ],
    },
    {
      id: "check-it",
      title: "4. Check it",
      body: [
        "Open your website and look for the chat bubble in the corner. The first time the widget loads on one of your allowed domains, **Install the snippet** is ticked off in your setup list on **Home**.",
        "No bubble? Go to [Troubleshooting](/docs/troubleshooting).",
      ],
    },
  ],
};

export const platforms: Doc = {
  slug: "platforms",
  title: "Platform guides",
  description:
    "Where the snippet goes on the platform your website runs on. Allow your domain first, whichever one you use.",
  intro: [
    <Note key="replace" title="Use your own snippet">
      Every example says `your-workspace-id`. Copy the real one from **Home**,
      under **Install**, in your dashboard.
    </Note>,
  ],
  sections: [
    {
      id: "website-builders",
      title: "Website builders",
      body: ["No coding needed. You're looking for the footer code setting."],
      sections: [
        {
          id: "wordpress",
          title: "WordPress",
          body: [
            <List
              key="list"
              items={[
                "Install a plugin that adds code to every page, such as WPCode.",
                "Open its header and footer settings and paste the snippet into the **footer** box.",
                "Save, then clear your cache if you use a caching plugin.",
              ]}
            />,
            "Avoid pasting it into your theme's files. A theme update would remove it.",
          ],
        },
        {
          id: "shopify",
          title: "Shopify",
          body: [
            <List
              key="list"
              items={[
                "In your admin, open **Online Store**, then **Themes**.",
                "Open the menu next to your theme and choose **Edit code**.",
                "Open `layout/theme.liquid`, paste the snippet just above `</body>`, and save.",
              ]}
            />,
            "Allow your own domain and your `.myshopify.com` address if people use both.",
          ],
        },
        {
          id: "webflow",
          title: "Webflow",
          body: [
            <List
              key="list"
              items={[
                "Open your site's settings and go to **Custom code**.",
                "Paste the snippet into **Footer code** and save.",
                "Publish the site. Custom code doesn't run in the designer.",
              ]}
            />,
            "Testing on `your-site.webflow.io`? Add that domain as well.",
          ],
        },
        {
          id: "other-builders",
          title: "Any other builder",
          body: [
            "Look for a setting called custom code, code injection or footer code, and paste the snippet there. If your plan doesn't let you add your own scripts, the widget can't be installed on it.",
          ],
        },
      ],
    },
    {
      id: "frameworks",
      title: "Frameworks",
      body: [
        "Add it to the layout that every page shares. The widget stays open while people move between pages, so you don't need to load it again on each route.",
      ],
      sections: [
        {
          id: "nextjs",
          title: "Next.js",
          body: [
            "Use `next/script` in your root layout:",
            <Snippet
              key="code"
              code={nextLayout}
              title="app/layout.tsx"
              language="tsx"
            />,
          ],
        },
        {
          id: "react-and-vite",
          title: "React, Vue and other Vite apps",
          body: [
            "Paste it into `index.html`, not into a component:",
            <Snippet key="code" code={viteIndex} title="index.html" />,
          ],
        },
      ],
    },
    {
      id: "tag-managers",
      title: "Tag managers",
      body: [
        "Tag managers such as Google Tag Manager can drop the `data-workspace` attribute from a pasted snippet. Create the script yourself in a custom HTML tag, and fire it on all pages:",
        <Snippet key="code" code={tagManager} title="Custom HTML tag" />,
      ],
    },
    {
      id: "security-policy",
      title: "Sites with a content security policy",
      body: [
        "If your website sends a `Content-Security-Policy` header, it needs to allow our script and the frame the chat opens in. Add these to the policy you already have:",
        <Snippet
          key="code"
          code={csp}
          title="Response header"
          language="bash"
        />,
      ],
    },
    {
      id: "test-on-your-computer",
      title: "Testing on your own computer",
      body: [
        "Add `localhost` to your allowed domains, and remove it when you're done. The port doesn't matter. Open your site as `localhost`, because `127.0.0.1` isn't accepted.",
      ],
    },
  ],
};

export const linking: Doc = {
  slug: "how-linking-works",
  title: "How linking works",
  description:
    "What happens between your website and MovinDesk, and why it's safe without an API key.",
  sections: [
    {
      id: "what-happens",
      title: "What happens when your page loads",
      body: [
        <Flow
          key="flow"
          label="From your page to an open chat"
          nodes={[
            {
              icon: CodeXmlIcon,
              title: "Your page loads the script",
              description:
                "The snippet asks for a small file. Your page doesn't wait for it.",
            },
            {
              icon: IdCardIcon,
              title: "The script reads your workspace ID",
              description:
                "It adds one hidden frame to your page and opens your workspace's chat in it.",
              exit: {
                label: "No ID",
                description: "It stops, and leaves a warning in the console.",
              },
            },
            {
              icon: GlobeLockIcon,
              title: "MovinDesk checks the domain",
              description:
                "Is the page that's asking on this workspace's list of allowed domains?",
              exit: {
                label: "Not on the list",
                description:
                  "The browser blocks the frame. Visitors see your page as normal, with no chat.",
              },
            },
            {
              icon: PanelBottomIcon,
              title: "The bubble appears",
              description:
                "With the color, name, greeting and position from your dashboard.",
            },
            {
              icon: MessageCircleIcon,
              title: "The visitor gets a pass",
              description:
                "On their first visit, they get a private token that opens their own conversation and nobody else's.",
            },
          ]}
        />,
      ],
    },
    {
      id: "why-no-key",
      title: "Why there's no API key",
      body: [
        "An API key proves who's asking, so it only works while it's secret. Everything on a web page can be read by anyone who opens it. A key pasted there would be public within a minute, and somebody else could use it.",
        "So the widget doesn't rely on a secret. It uses three checks that still hold when everyone can read your page's code:",
        <DataTable
          key="checks"
          head={["Check", "Question it answers", "Where it lives"]}
          rows={[
            ["Workspace ID", "Whose chat is this?", "In your page, public"],
            [
              "Allowed domains",
              "May it open on this website?",
              "In your dashboard, checked by our server",
            ],
            [
              "Visitor token",
              "Which conversation may this person read?",
              "In the visitor's browser, signed by our server",
            ],
          ]}
        />,
        "The keys that do matter, the ones for the AI models and the database, stay on our servers. They never reach your website, and you never have to handle them.",
      ],
    },
    {
      id: "what-if-someone-copies-it",
      title: "What if someone copies my snippet?",
      body: [
        "Their page loads the script, our server sees a domain that isn't on your list, and the visitor's browser refuses to show the chat.",
        <Note key="public" title="Treat your agent as public" tone="warning">
          Allowed domains stop other websites from using your chat. They
          don&apos;t hide what the agent knows, because any visitor to your own
          site can ask it anything. Only add documents you&apos;d be happy for
          every visitor to read.
        </Note>,
      ],
    },
    {
      id: "what-the-widget-stores",
      title: "What it knows about visitors",
      body: [
        "Visitors never sign in. The token in their browser lets them reload the page and keep their conversation, and it works for 30 days after it was last renewed.",
        "To give your team some context, each conversation shows:",
        <List
          key="details"
          items={[
            "country and city, worked out from the connection. The IP address itself isn't stored",
            "language and time zone",
            "device, browser and operating system",
            "the page they're on, and the page that sent them there",
          ]}
        />,
      ],
    },
    {
      id: "api-and-webhooks",
      title: "Is there an API or webhooks?",
      body: [
        "Not for your own code yet. The snippet is the only way to connect a website, and MovinDesk doesn't send events to other tools.",
      ],
    },
  ],
};

export const troubleshooting: Doc = {
  slug: "troubleshooting",
  title: "Troubleshooting",
  description: "Start with what you see, and work down the list.",
  sections: [
    {
      id: "no-bubble",
      title: "The chat bubble doesn't appear",
      body: [
        "Check these in order. The first one is the cause most of the time.",
        <Steps key="steps">
          <Step title="Is the exact domain allowed?">
            {[
              "Compare the address in your browser with the list on **Home**. `www.example.com` and `example.com` are two different entries.",
            ]}
          </Step>
          <Step title="Is the snippet on the page?">
            {[
              "Open your website, right-click, choose **View page source**, and search for `embed.js`. If it isn't there, your change hasn't been published, or a cache is serving the old page.",
            ]}
          </Step>
          <Step title="Is the workspace ID complete?">
            {[
              "Look at `data-workspace` and compare it with your dashboard. If it's missing, the browser console says: `MovinDesk: add data-workspace to the embed script.`",
            ]}
          </Step>
          <Step title="Is it a normal script?">
            {[
              'The snippet must not have `type="module"`. Some build tools add it. Paste the snippet into the HTML instead of importing it.',
            ]}
          </Step>
          <Step title="Is something blocking it?">
            {[
              "Turn off ad blockers for a moment. If your site has a content security policy, [allow our script and frame](/docs/platforms#security-policy).",
            ]}
          </Step>
        </Steps>,
      ],
    },
    {
      id: "reading-the-console",
      title: "What the browser console tells you",
      body: [
        "Press F12 and open **Console**. These are the messages to look for:",
        <DataTable
          key="console"
          head={["Message mentions", "What it means", "Fix"]}
          rows={[
            [
              "`frame-ancestors`",
              "This domain isn't on your list.",
              "Add it under **Allowed domains**.",
            ],
            [
              "`script-src` or `frame-src`",
              "Your own website's security policy blocks us.",
              "[Update the policy](/docs/platforms#security-policy).",
            ],
            [
              "`add data-workspace`",
              "The workspace ID is missing.",
              "Copy the whole snippet again.",
            ],
            [
              "`ERR_BLOCKED_BY_CLIENT`",
              "A browser extension stopped it.",
              "Try a private window without extensions.",
            ],
          ]}
        />,
      ],
    },
    {
      id: "chat-problems",
      title: "The chat opens, but something's off",
      body: [
        <Answers
          key="answers"
          items={[
            {
              question: "Every question goes to a person",
              answer: [
                "Open a message in your inbox and choose **How the agent handled this**. It gives the reason. The usual ones:",
                <List
                  key="list"
                  items={[
                    "no source is **Ready** yet, so the agent is off",
                    "your documents don't cover the question, or say it in very different words",
                    "your plan's AI replies are used up. See **Billing**",
                  ]}
                />,
              ],
            },
            {
              question: "The agent gives an outdated answer",
              answer: [
                "Your inbox lists the source behind each answer. Fix that document and upload it again **with the same file name**, so it replaces the old one instead of sitting next to it.",
              ],
            },
            {
              question: "There are no suggested questions",
              answer: [
                "They're written from your knowledge base, so they appear once a source is ready. They're hidden after a visitor sends their first message.",
              ],
            },
            {
              question: "A source says Failed",
              answer: [
                "The reason is shown next to it, such as a password on the file or an old format like .xls. If it was only a hiccup on our side, it's tried again by itself.",
              ],
            },
          ]}
        />,
      ],
    },
    {
      id: "related",
      title: "Related pages",
      body: [
        <LinkCards
          key="links"
          links={[
            {
              title: "Platform guides",
              description: "Where to paste the snippet, for each platform.",
              href: "/docs/platforms",
            },
            {
              title: "How the agent decides",
              description:
                "Why a message was answered, declined or handed off.",
              href: "/docs/agent",
            },
          ]}
        />,
      ],
    },
  ],
};
