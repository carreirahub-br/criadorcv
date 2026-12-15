(function () {
  var STORAGE_KEY = "criador-curriculo:resume:v1";
  var LEGACY_STORAGE_KEY = "carreirahub:resume:v1";
  var JOB_KEY = "criador-curriculo:job:v1";
  var CHAT_KEY = "criador-curriculo:chat:v1";
  var MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

  function emptyResume() {
    return {
      template: "classico",
      personal: { name: "", title: "", email: "", phone: "", city: "", linkedin: "", website: "" },
      summary: "",
      experiences: [],
      education: [],
      skills: [],
      languages: [],
      courses: [],
    };
  }

  var BLANK_ITEMS = {
    experiences: function () {
      return { role: "", company: "", city: "", start: "", end: "", current: false, description: "" };
    },
    education: function () {
      return { course: "", institution: "", start: "", end: "", status: "concluido" };
    },
    languages: function () {
      return { name: "", level: "intermediario" };
    },
    courses: function () {
      return { name: "", institution: "", year: "" };
    },
  };

  function merge(base, saved) {
    var result = emptyResume();
    if (!saved || typeof saved !== "object") return result;
    Object.keys(result).forEach(function (key) {
      if (saved[key] === undefined) return;
      if (Array.isArray(result[key])) {
        result[key] = Array.isArray(saved[key]) ? saved[key] : [];
      } else if (typeof result[key] === "object") {
        result[key] = Object.assign({}, base[key], saved[key]);
      } else {
        result[key] = saved[key];
      }
    });
    return result;
  }

  function loadMessages(raw) {
    var parsed;
    try {
      parsed = JSON.parse(raw);
    } catch (error) {
      return [];
    }
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter(function (message) {
        return (
          message &&
          (message.role === "user" || message.role === "assistant") &&
          typeof message.content === "string"
        );
      })
      .slice(-40)
      .map(function (message) {
        return {
          role: message.role,
          content: message.content.slice(0, 2000),
          patch: message.patch && typeof message.patch === "object" ? message.patch : null,
          analysis: message.analysis && typeof message.analysis === "object" ? message.analysis : null,
          applied: !!message.applied,
          dismissed: !!message.dismissed,
        };
      });
  }

  function formatMonth(value) {
    if (!value) return "";
    var parts = String(value).split("-");
    if (parts.length < 2) return value;
    var month = parseInt(parts[1], 10);
    if (!month || month < 1 || month > 12) return value;
    return MONTHS[month - 1] + "/" + parts[0];
  }

  document.addEventListener("alpine:init", function () {
    window.Alpine.data("resumeBuilder", function () {
      return {
        data: emptyResume(),
        view: "edit",
        skillInput: "",
        savedAt: "",
        storageError: false,
        saveTimer: null,
        job: "",
        messages: [],
        chatInput: "",
        chatError: "",
        chatBusy: false,
        pdfBusy: false,
        pdfDragOver: false,
        pdfError: "",
        pdfStatus: "",
        assistantEnabled: false,
        assistantTimer: null,
        scale: 1,
        sheetHeight: 0,

        educationStatus: {
          concluido: "Concluído",
          cursando: "Cursando",
          trancado: "Trancado",
        },
        languageLevels: {
          basico: "Básico",
          intermediario: "Intermediário",
          avancado: "Avançado",
          fluente: "Fluente",
          nativo: "Nativo",
        },

        init: function () {
          this.assistantEnabled = this.$el.dataset.assistantEnabled === "true";
          try {
            var raw = window.localStorage.getItem(STORAGE_KEY);
            if (!raw) {
              raw = window.localStorage.getItem(LEGACY_STORAGE_KEY);
              if (raw) {
                window.localStorage.setItem(STORAGE_KEY, raw);
                window.localStorage.removeItem(LEGACY_STORAGE_KEY);
              }
            }
            if (raw) this.data = merge(emptyResume(), JSON.parse(raw));
            var storedJob = window.localStorage.getItem(JOB_KEY);
            this.job = storedJob ? storedJob.slice(0, 8000) : "";
            var storedChat = window.localStorage.getItem(CHAT_KEY);
            if (storedChat) this.messages = loadMessages(storedChat);
          } catch (error) {
            this.storageError = true;
          }
          this.$watch("data", this.scheduleSave.bind(this), { deep: true });
          this.$watch("job", this.persistAssistant.bind(this));
          this.$watch("messages", this.persistAssistant.bind(this));
          this.$watch("view", this.fitSheet.bind(this));
          if (window.ResizeObserver && this.$refs.frame) {
            var observer = new ResizeObserver(this.fitSheet.bind(this));
            observer.observe(this.$refs.frame.parentElement);
            observer.observe(this.$refs.sheet);
          }
          this.$nextTick(this.fitSheet.bind(this));
        },

        fitSheet: function () {
          var frame = this.$refs.frame;
          var sheet = this.$refs.sheet;
          if (!frame || !sheet) return;
          var container = frame.parentElement;
          var style = window.getComputedStyle(container);
          var available =
            container.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
          if (available <= 0) return;
          this.scale = Math.min(1, available / sheet.offsetWidth);
          this.sheetHeight = sheet.offsetHeight;
        },

        get frameStyle() {
          if (!this.sheetHeight) return "";
          return "height:" + Math.ceil(this.sheetHeight * this.scale) + "px";
        },

        get sheetStyle() {
          return "transform:scale(" + this.scale + ");margin-left:" + (this.scale < 1 ? "0" : "auto");
        },

        scheduleSave: function () {
          var self = this;
          window.clearTimeout(this.saveTimer);
          this.saveTimer = window.setTimeout(function () {
            try {
              window.localStorage.setItem(STORAGE_KEY, JSON.stringify(self.data));
              var now = new Date();
              self.savedAt =
                String(now.getHours()).padStart(2, "0") + ":" + String(now.getMinutes()).padStart(2, "0");
              self.storageError = false;
            } catch (error) {
              self.storageError = true;
            }
          }, 400);
        },

        addItem: function (section) {
          this.data[section].push(BLANK_ITEMS[section]());
        },

        removeItem: function (section, index) {
          this.data[section].splice(index, 1);
        },

        moveItem: function (section, index, offset) {
          var target = index + offset;
          var list = this.data[section];
          if (target < 0 || target >= list.length) return;
          var item = list.splice(index, 1)[0];
          list.splice(target, 0, item);
        },

        addSkill: function () {
          var self = this;
          this.skillInput.split(",").forEach(function (raw) {
            var value = raw.trim().slice(0, 60);
            var exists = self.data.skills.some(function (skill) {
              return skill.toLowerCase() === value.toLowerCase();
            });
            if (value && !exists) self.data.skills.push(value);
          });
          this.skillInput = "";
        },

        removeSkill: function (index) {
          this.data.skills.splice(index, 1);
        },

        clearAll: function () {
          if (!window.confirm("Apagar o currículo, a vaga e a conversa com o assistente neste navegador?")) return;
          this.data = emptyResume();
          this.job = "";
          this.messages = [];
          this.chatInput = "";
          this.chatError = "";
          this.chatBusy = false;
          try {
            window.localStorage.removeItem(STORAGE_KEY);
            window.localStorage.removeItem(LEGACY_STORAGE_KEY);
            window.localStorage.removeItem(JOB_KEY);
            window.localStorage.removeItem(CHAT_KEY);
          } catch (error) {
            this.storageError = true;
          }
          this.savedAt = "";
        },

        persistAssistant: function () {
          var self = this;
          window.clearTimeout(this.assistantTimer);
          this.assistantTimer = window.setTimeout(function () {
            try {
              window.localStorage.setItem(JOB_KEY, self.job);
              window.localStorage.setItem(
                CHAT_KEY,
                JSON.stringify(
                  self.messages.slice(-40).map(function (message) {
                    return {
                      role: message.role,
                      content: message.content,
                      patch: message.patch || null,
                      analysis: message.analysis || null,
                      applied: !!message.applied,
                      dismissed: !!message.dismissed,
                    };
                  })
                )
              );
            } catch (error) {
              self.storageError = true;
            }
          }, 400);
        },

        scrollChat: function () {
          var log = this.$refs.chatLog;
          if (log) log.scrollTop = log.scrollHeight;
        },

        assistantContext: function () {
          var data = this.data;
          if ((data.personal.title || "").trim() || (data.summary || "").trim() || data.skills.length) return true;
          return data.experiences.some(function (item) {
            return (item.role || "").trim() || (item.company || "").trim() || (item.description || "").trim();
          });
        },

        chatResume: function () {
          return {
            title: this.data.personal.title || "",
            summary: this.data.summary || "",
            experiences: this.data.experiences.slice(0, 20).map(function (item) {
              return {
                role: item.role || "",
                company: item.company || "",
                description: item.description || "",
              };
            }),
            skills: this.data.skills.slice(0, 40),
          };
        },

        sendChat: async function () {
          var typed = this.chatInput.trim().slice(0, 2000);
          var text = typed;
          if (!text && this.job.trim()) {
            text = "Analise a compatibilidade deste currículo com a vaga e sugira o resumo e as experiências, sem inventar experiência.";
          }
          if (!text || this.chatBusy || !this.assistantEnabled) return;
          if (!this.job.trim() && !this.assistantContext()) {
            this.chatError = "Cole a descrição da vaga ou preencha cargo, resumo, experiência ou habilidades.";
            return;
          }
          this.chatError = "";
          var history = this.messages.map(function (message) {
            return { role: message.role, content: message.content };
          });
          history.push({ role: "user", content: text });
          history = history.slice(-20);
          this.messages.push({
            role: "user",
            content: text,
            patch: null,
            analysis: null,
            applied: false,
            dismissed: false,
          });
          this.chatInput = "";
          this.chatBusy = true;
          var self = this;
          this.$nextTick(function () {
            self.scrollChat();
          });
          try {
            var response = await fetch("/api/chat", {
              method: "POST",
              headers: { "Content-Type": "application/json", Accept: "application/json" },
              body: JSON.stringify({
                job: this.job.slice(0, 8000),
                messages: history,
                resume: this.chatResume(),
              }),
            });
            var payload = {};
            try {
              payload = await response.json();
            } catch (parseError) {
              payload = {};
            }
            if (!response.ok) {
              this.messages.pop();
              this.chatInput = typed;
              this.chatError =
                payload && typeof payload.detail === "string"
                  ? payload.detail
                  : "Não foi possível enviar. Tente de novo.";
              return;
            }
            this.messages.push({
              role: "assistant",
              content: typeof payload.message === "string" ? payload.message : "",
              patch: payload.patch && typeof payload.patch === "object" ? payload.patch : null,
              analysis: payload.analysis && typeof payload.analysis === "object" ? payload.analysis : null,
              applied: false,
              dismissed: false,
            });
          } catch (error) {
            this.messages.pop();
            this.chatInput = typed;
            this.chatError = "Sem conexão com o servidor. Tente de novo.";
          } finally {
            this.chatBusy = false;
            this.persistAssistant();
            this.$nextTick(function () {
              self.scrollChat();
            });
          }
        },

        applyPatch: function (index) {
          var message = this.messages[index];
          if (!message || !message.patch || message.applied) return;
          var patch = message.patch;
          if (typeof patch.title === "string" && patch.title.trim()) {
            this.data.personal.title = patch.title.trim().slice(0, 100);
          }
          if (typeof patch.summary === "string" && patch.summary.trim()) {
            this.data.summary = patch.summary.trim().slice(0, 800);
          }
          var experiences = this.data.experiences;
          (patch.experiences || []).forEach(function (item) {
            if (!item || typeof item.index !== "number") return;
            var target = experiences[item.index];
            if (!target || typeof item.description !== "string" || !item.description.trim()) return;
            target.description = item.description.trim().slice(0, 1200);
          });
          if (Array.isArray(patch.skills) && patch.skills.length) {
            var next = [];
            var seen = {};
            patch.skills.forEach(function (skill) {
              if (typeof skill !== "string") return;
              var value = skill.trim().slice(0, 60);
              var key = value.toLowerCase();
              if (!value || seen[key]) return;
              seen[key] = true;
              next.push(value);
            });
            if (next.length) this.data.skills = next;
          }
          message.applied = true;
        },

        dismissPatch: function (index) {
          var message = this.messages[index];
          if (!message || message.applied) return;
          message.dismissed = true;
        },

        termsLabel: function (items) {
          return (items || [])
            .map(function (item) {
              return item && item.termo ? item.termo : "";
            })
            .filter(Boolean)
            .join(", ");
        },

        requirementLabel: function (item) {
          var category = {
            obrigatorio: "Obrigatório",
            desejavel: "Desejável",
            responsabilidade: "Responsabilidade",
          }[item && item.categoria] || "";
          var status = {
            atendido: "Atendido",
            parcialmente_atendido: "Parcialmente atendido",
            nao_identificado: "Não identificado",
            nao_aplicavel: "Não aplicável",
          }[item && item.status] || "";
          return [category, status].filter(Boolean).join(" · ");
        },

        priorityLabel: function (value) {
          return { alta: "Prioridade alta", media: "Prioridade média", baixa: "Prioridade baixa" }[value] || "Melhoria";
        },

        hasPatch: function (message) {
          var patch = message && message.patch;
          if (!patch) return false;
          return !!(
            (typeof patch.title === "string" && patch.title.trim()) ||
            (typeof patch.summary === "string" && patch.summary.trim()) ||
            (patch.experiences && patch.experiences.length) ||
            (patch.skills && patch.skills.length)
          );
        },

        exportPdf: function () {
          window.print();
        },

        handlePdfDrop: function (event) {
          this.pdfDragOver = false;
          var files = event.dataTransfer && event.dataTransfer.files;
          if (files && files.length) {
            this.uploadPdf(files[0]);
          }
        },

        handlePdfSelect: function (event) {
          var files = event.target && event.target.files;
          if (files && files.length) {
            this.uploadPdf(files[0]);
          }
          if (event.target) event.target.value = "";
        },

        uploadPdf: async function (file) {
          if (!file) return;
          this.pdfError = "";
          this.pdfStatus = "";
          if (file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
            this.pdfError = "Selecione um arquivo no formato PDF.";
            return;
          }
          this.pdfBusy = true;
          try {
            var form = new FormData();
            form.append("file", file);
            var response = await fetch("/api/parse-pdf", {
              method: "POST",
              body: form,
            });
            var payload = await response.json().catch(function () { return {}; });
            if (!response.ok) {
              this.pdfError = payload.detail || "Não foi possível ler o PDF.";
              return;
            }
            if (payload.personal && typeof payload.personal === "object") {
              Object.keys(this.data.personal).forEach(function (key) {
                if (payload.personal[key]) {
                  this.data.personal[key] = payload.personal[key];
                }
              }, this);
            }
            if (payload.summary) this.data.summary = payload.summary;
            if (Array.isArray(payload.experiences) && payload.experiences.length) {
              this.data.experiences = payload.experiences;
            }
            if (Array.isArray(payload.education) && payload.education.length) {
              this.data.education = payload.education;
            }
            if (Array.isArray(payload.skills) && payload.skills.length) {
              this.data.skills = payload.skills;
            }
            if (Array.isArray(payload.languages) && payload.languages.length) {
              this.data.languages = payload.languages;
            }
            if (Array.isArray(payload.courses) && payload.courses.length) {
              this.data.courses = payload.courses;
            }
            this.scheduleSave();
            this.pdfStatus = "Currículo importado! Confira os campos e a pré-visualização ao lado para ajustar o que precisar.";
          } catch (error) {
            this.pdfError = "Erro de conexão ao enviar o PDF.";
          } finally {
            this.pdfBusy = false;
          }
        },

        period: function (start, end, current) {
          var from = formatMonth(start);
          var to = current ? "atual" : formatMonth(end);
          if (from && to) return from + " – " + to;
          return from || to;
        },

        bullets: function (text) {
          return String(text || "")
            .split("\n")
            .map(function (line) {
              return line.replace(/^[\s•\-*]+/, "").trim();
            })
            .filter(Boolean);
        },

        contacts: function () {
          var p = this.data.personal;
          return [p.email, p.phone, p.city, p.linkedin, p.website].filter(function (value) {
            return value && value.trim();
          });
        },

        get progress() {
          var d = this.data;
          var checks = [
            d.personal.name,
            d.personal.title,
            d.personal.email || d.personal.phone,
            d.summary,
            d.experiences.length,
            d.education.length,
            d.skills.length,
          ];
          var done = checks.filter(Boolean).length;
          return Math.round((done / checks.length) * 100);
        },

        get missingFields() {
          var d = this.data;
          var missing = [];
          if (!d.personal.name) missing.push("Nome completo");
          if (!d.personal.title) missing.push("Cargo / objetivo");
          if (!d.personal.email && !d.personal.phone) missing.push("E-mail ou telefone");
          if (!d.summary) missing.push("Resumo profissional");
          if (!d.experiences.length) missing.push("Experiência profissional");
          if (!d.education.length) missing.push("Formação acadêmica");
          if (!d.skills.length) missing.push("Habilidades");
          return missing;
        },

        get isEmpty() {
          var d = this.data;
          return (
            !d.personal.name &&
            !d.personal.title &&
            !d.summary &&
            !d.experiences.length &&
            !d.education.length &&
            !d.skills.length &&
            !d.languages.length &&
            !d.courses.length
          );
        },
      };
    });
  });
})();
