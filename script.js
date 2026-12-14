/* ==========================================================================
   Cofre de Hades — site de demonstração

   ⬇⬇⬇  LINK DO CHECKOUT  ⬇⬇⬇
   Cole abaixo a URL do seu checkout (Mercado Pago, Stripe, Kiwify,
   Hotmart…). Exemplo:
     const CHECKOUT_URL = "https://www.mercadopago.com.br/subscriptions/...";
   Enquanto estiver vazio (""), os botões "Assinar" rolam até a seção
   de planos em vez de abrir o pagamento.
   ========================================================================== */
const CHECKOUT_URL = "";

(function () {
  "use strict";

  /* Botões de assinatura: apontam para o checkout quando configurado */
  document.querySelectorAll(".js-checkout").forEach((btn) => {
    if (CHECKOUT_URL) {
      btn.setAttribute("href", CHECKOUT_URL);
      btn.setAttribute("target", "_blank");
      btn.setAttribute("rel", "noopener");
    } else {
      btn.setAttribute("href", "#planos");
    }
  });

  /* Sombra da barra ao rolar */
  const nav = document.querySelector(".nav");
  const onScroll = () => nav.classList.toggle("nav--scrolled", window.scrollY > 8);
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  /* Menu mobile */
  const toggle = document.getElementById("nav-toggle");
  const links = document.getElementById("nav-links");
  if (toggle && links) {
    toggle.addEventListener("click", () => {
      const open = links.classList.toggle("nav__links--open");
      toggle.classList.toggle("nav__toggle--open", open);
      toggle.setAttribute("aria-expanded", String(open));
      toggle.setAttribute("aria-label", open ? "Fechar menu" : "Abrir menu");
    });
    links.addEventListener("click", (event) => {
      if (event.target.closest("a")) {
        links.classList.remove("nav__links--open");
        toggle.classList.remove("nav__toggle--open");
        toggle.setAttribute("aria-expanded", "false");
      }
    });
  }

  /* Animação de entrada ao aparecer na tela */
  const revealEls = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("reveal--visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12 }
    );
    revealEls.forEach((el) => observer.observe(el));
  } else {
    revealEls.forEach((el) => el.classList.add("reveal--visible"));
  }

  /* FAQ: abre uma pergunta por vez */
  document.querySelectorAll(".faq").forEach((item) => {
    item.addEventListener("toggle", () => {
      if (item.open) {
        document.querySelectorAll(".faq[open]").forEach((other) => {
          if (other !== item) other.open = false;
        });
      }
    });
  });
})();
