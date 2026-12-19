import { AnimatePresence, motion } from "framer-motion";
import Head from "next/head";
import { useRouter } from "next/router";
import { Toaster } from "react-hot-toast";

import AuthGate from "@/components/AuthGate";
import Footer from "@/components/Footer";
import Navbar from "@/components/Navbar";
import Assistant from "@/components/Assistant";
import DemoGuide from "@/components/DemoGuide";
import Onboarding from "@/components/Onboarding";
import { AuthProvider } from "@/lib/auth";
import { LanguageKeyed, LanguageProvider } from "@/lib/i18n";
import { EASE } from "@/lib/theme";
import { ConfigProvider } from "@/lib/useConfig";
import "@/styles/globals.css";

export default function App({ Component, pageProps }) {
  const router = useRouter();
  return (
    <AuthProvider>
    <LanguageProvider>
    <ConfigProvider>
      <Head>
        <title>FactFlow — Rumours spread. Facts flow.</title>
        <meta name="viewport" content="width=device-width, initial-scale=1" />
      </Head>
      <Navbar />
      <AnimatePresence mode="wait" initial={false}>
        <motion.main
          key={router.pathname}
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -20 }}
          transition={{ duration: 0.4, ease: EASE }}
          style={{ paddingTop: "var(--nav-height)" }}
        >
          <LanguageKeyed>
            <AuthGate>
              <Component {...pageProps} />
            </AuthGate>
          </LanguageKeyed>
        </motion.main>
      </AnimatePresence>
      <Footer />
      <Onboarding />
      <DemoGuide />
      <Assistant />
      <Toaster
        position="bottom-center"
        toastOptions={{
          style: {
            background: "#ffffff",
            color: "#18181b",
            border: "1px solid #d4d4d8",
            fontFamily: "var(--font-body)",
            fontSize: 14,
          },
        }}
      />
    </ConfigProvider>
    </LanguageProvider>
    </AuthProvider>
  );
}
