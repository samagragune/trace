import { Demo } from "@/components/site/demo";
import { Hero } from "@/components/site/hero";
import { Nav } from "@/components/site/nav";
import { Closing, Footer, How, Providers, Safety, Usage, UseCases } from "@/components/site/sections";

export default function App() {
  return (
    <>
      <a
        href="#main"
        className="absolute left-[-9999px] top-2 z-[100] rounded bg-lemon px-3.5 py-2 font-semibold text-charcoal focus:left-2"
      >
        Skip to content
      </a>
      <Nav />
      <main id="main">
        <Hero />
        <Demo />
        <How />
        <UseCases />
        <Safety />
        <Usage />
        <Providers />
        <Closing />
      </main>
      <Footer />
    </>
  );
}
