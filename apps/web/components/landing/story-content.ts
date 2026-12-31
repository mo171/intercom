/** Copy for the sections below the first screen. Oakline is an example store. */

export const demoStore = {
  agentName: "Oakline Agent",
  status: "Usually replies right away",
  greeting: "Hi there! How can we help you today?",
  visitorName: "Visitor from Pune",
  visitorSeed: "oakline-visitor-4",
  member: "Asha",
};

export type DemoMessage =
  | { author: "visitor"; body: string }
  | { author: "agent"; body: string; source?: string }
  | { author: "member"; body: string }
  /** The same moment, worded for each side of the conversation. */
  | { author: "system"; visitor: string; team: string };

export type DemoState = "Agent" | "You";

export type Scenario = {
  id: string;
  title: string;
  description: string;
  state: DemoState;
  handling: { classification: string; search: string; outcome: string };
  messages: DemoMessage[];
};

export const showcase = {
  headline: "Watch it know its limits",
  subhead:
    "One conversation, seen from both sides: the widget on your website, and the inbox where your team follows along.",
  scenarios: [
    {
      id: "answers",
      title: "It answers",
      description: "When your knowledge base covers the question.",
      state: "Agent",
      handling: {
        classification: "Support question",
        search: "Found a match in returns-policy.pdf",
        outcome: "Answered from the knowledge base",
      },
      messages: [
        {
          author: "visitor",
          body: "Can I return a lamp if I've already opened the box?",
        },
        {
          author: "agent",
          body: "Yes. You have 30 days from delivery, opened or not. Pack it in the original box and start the return from your order page.",
          source: "returns-policy.pdf",
        },
        { author: "visitor", body: "Who pays for the shipping?" },
        {
          author: "agent",
          body: "We do. The prepaid label is in your confirmation email.",
          source: "returns-policy.pdf",
        },
      ],
    },
    {
      id: "declines",
      title: "It declines",
      description: "When the message has nothing to do with your business.",
      state: "Agent",
      handling: {
        classification: "Off-topic",
        search: "Knowledge base not searched",
        outcome: "Declined as off-topic",
      },
      messages: [
        {
          author: "visitor",
          body: "Can you write my history essay? 500 words on the Silk Road.",
        },
        {
          author: "agent",
          body: "I can't help with that one, but I'm happy to help with anything about Oakline, like orders, returns or lamp care.",
        },
        {
          author: "visitor",
          body: "Fair enough. How do I clean a brass lamp?",
        },
        {
          author: "agent",
          body: "Use a soft dry cloth. For marks, add a little mild soap, then dry it straight away. Skip metal polish, it strips the lacquer.",
          source: "lamp-care.md",
        },
      ],
    },
    {
      id: "hands-off",
      title: "It hands off",
      description: "When it isn't sure, a person on your team takes over.",
      state: "You",
      handling: {
        classification: "Support question",
        search: "Nothing matched closely enough",
        outcome: "Handed off to your team",
      },
      messages: [
        {
          author: "visitor",
          body: "Can you match the walnut stain on a table I bought in 2019?",
        },
        {
          author: "system",
          visitor:
            "We couldn't find the answer to that, so we're bringing in a person. They'll reply here shortly.",
          team: "Handed to you: the knowledge base doesn't cover this",
        },
        {
          author: "member",
          body: "Hi, Asha here. Send me a photo in daylight and I'll match it by hand.",
        },
        { author: "visitor", body: "Amazing, taking one now!" },
      ],
    },
  ] satisfies Scenario[] as Scenario[],
};

/** The rest of the example inbox, behind the open conversation. */
export const demoInbox = [
  {
    seed: "oakline-visitor-9",
    name: "Visitor from Berlin",
    preview: "Is the desk lamp back in stock?",
    age: "7m",
    state: "Agent",
  },
  {
    seed: "oakline-visitor-2",
    name: "Visitor from Austin",
    preview: "Can I talk to a person?",
    age: "12m",
    state: "Waiting",
  },
  {
    seed: "oakline-visitor-7",
    name: "Visitor from Lyon",
    preview: "Perfect, thank you!",
    age: "31m",
    state: "Closed",
  },
] as const;

export const steps = {
  headline: "Live in three steps",
  items: [
    {
      title: "Add what you know",
      body: "Upload PDFs, Word, Excel, PowerPoint or pictures, or paste text in. The agent answers from these sources and nothing else, and suggests first questions from them.",
    },
    {
      title: "Make it yours",
      body: "Pick a color, a name and a greeting, and see the widget change as you do. Try a color here.",
    },
    {
      title: "Paste one snippet",
      body: "Add it to your website before the closing body tag. The widget only loads on the domains you allow.",
    },
  ],
  sources: [
    { name: "returns-policy.pdf", meta: "Ready, 14 chunks", ready: true },
    { name: "lamp-care.md", meta: "Ready, 6 chunks", ready: true },
    { name: "Shipping times", meta: "Processing", ready: false },
  ],
  suggested: ["How do returns work?", "How do I clean a brass lamp?"],
};

export const team = {
  headline: "Your team takes the hard ones",
  subhead:
    "Everything the agent does lands in one shared inbox, so you can step in at any moment and see exactly what happened before you did.",
  suggestion: {
    title: "A head start on every reply",
    body: "Ask for a draft and it's written from your knowledge base, straight into the composer. Edit it, send it or ignore it. Visitors never see the draft.",
    question: "Here's the photo. Can you match this?",
    draft:
      "Thanks for the photo! That looks like our Dark Walnut finish from 2019. We can mix a small pot to match, and it usually takes two days.",
  },
  members: {
    title: "Everyone in the same inbox",
    body: "Invite people by email. Support members answer visitors, and owners also manage the knowledge base, the widget and billing.",
    list: [
      { name: "Asha", role: "Owner" },
      { name: "Ben", role: "Support" },
      { name: "Lena", role: "Support" },
    ],
  },
  takeOver: {
    title: "Take over, then hand it back",
    body: "Reply and the conversation is yours. When you're done, give it back to the agent.",
    events: ["You took over", "Handed back to the agent"],
  },
  trace: {
    title: "See why it said that",
    body: "Open any visitor message to see how the agent read it, what it found, and which words it quoted.",
    matches: [
      { name: "returns-policy.pdf", score: 0.9, used: true },
      { name: "lamp-care.md", score: 0.5, used: false },
    ],
  },
};

/** Keep in step with the plans in Kinde, which is what people are charged. */
export const pricing = {
  headline: "Start free, pay when it's busy",
  subhead:
    "You only use up an AI reply when the agent answers from your knowledge base. Small talk, declined messages and handoffs don't count.",
  plans: [
    {
      name: "Free",
      price: "₹0",
      period: "a month",
      description: "Every workspace starts here, with no card needed.",
      features: [
        "100 AI replies a month",
        "Knowledge base, widget and shared inbox",
        "Your team takes over when replies run out",
      ],
      cta: "Get started",
      featured: false,
    },
    {
      name: "Pro",
      price: "₹999",
      period: "a month",
      description:
        "For websites that get asked a lot. Upgrade from your billing page.",
      features: [
        "1,000 AI replies a month, then ₹2 each",
        "Everything in Free",
        "Reply suggestions for your team",
        "The agent never stops at a limit",
      ],
      cta: "Get started",
      featured: true,
    },
  ],
};

export const questions = {
  headline: "Good questions",
  items: [
    {
      question: "What happens when the agent doesn't know the answer?",
      answer:
        "It hands the conversation to your team and tells the visitor a person is on the way. In your inbox it's marked as waiting, with the reason next to it.",
    },
    {
      question: "Where do its answers come from?",
      answer:
        "Only from the sources you add to your knowledge base. In your inbox, each answer lists the sources it used, so you can check it. You can show them to visitors too.",
    },
    {
      question: "What can I add to the knowledge base?",
      answer:
        "PDF, Word, Excel, PowerPoint, CSV, web pages, text and pictures up to 10 MB each, or text you paste in. Scanned pages and charts are read too. Delete a source and the agent stops using it right away.",
    },
    {
      question: "Can visitors ask for a person?",
      answer:
        "Yes. There's a “Talk to a human” button in the widget while the agent is on.",
    },
    {
      question: "Which languages does it speak?",
      answer:
        "The agent replies in the visitor's language, even when your knowledge base is written in another one.",
    },
    {
      question: "What if I use up my free AI replies?",
      answer:
        "Your widget keeps working. New questions go to your team until the next cycle starts, or until you move to Pro.",
    },
  ],
};

export const closing = {
  headline: ["Get your", "evenings back"],
  subhead: "Set it up today, and let the agent take tonight's questions.",
  ctaLabel: "Get started",
};
