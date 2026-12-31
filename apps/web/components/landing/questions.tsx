import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { sections } from "./content";
import { Section } from "./section";
import { questions } from "./story-content";

export function Questions() {
  return (
    <Section
      id={sections.questions}
      headline={questions.headline}
      className="lg:grid lg:grid-cols-[1fr_1.6fr] lg:items-start"
    >
      <div data-reveal className="[--late:80ms]">
        <Accordion defaultValue={[questions.items[0]?.question]}>
          {questions.items.map((item) => (
            <AccordionItem key={item.question} value={item.question}>
              <AccordionTrigger className="-mx-4 gap-4 rounded-xl px-4 py-5 text-base hover:bg-muted/60 hover:no-underline md:text-lg">
                {item.question}
              </AccordionTrigger>
              <AccordionContent className="max-w-[60ch] pb-6 text-[15px]/relaxed text-muted-foreground md:text-base/relaxed">
                {item.answer}
              </AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>
      </div>
    </Section>
  );
}
