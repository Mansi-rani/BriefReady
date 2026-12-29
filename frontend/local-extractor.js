// Offline analysis for opening the workspace as a static page or local file.
// The field patterns and templates are generated from the backend rules.
(function () {
  "use strict";
  const { rules, templates } = globalThis.BriefReadyRules;
  const example = "I need a modern bakery website with online ordering. Launch in two weeks; we can launch after two months.";
  const normalize = (text) => text.trim().replace(/\s+/g, " ").toLowerCase();
  const projectTerms = {
    mobile: /\bmobile\s+app(?:lication)?\b/i,
    branding: /\b(?:brand\s+identity|branding\s+kit)\b/i,
    web: /\b(?:website|web\s+site|web\s+app(?:lication)?|web\s+portal|landing\s+page|online\s+store)\b/i,
  };
  function inferProjectType(sources, selected) {
    let current = selected;
    for (const source of sources) {
      const matches = Object.keys(projectTerms).filter((kind) => projectTerms[kind].test(source));
      if (matches.length === 1) { current = matches[0]; continue; }
      if (matches.length < 2) continue;
      const replacement = /\b(?:instead\s+of|rather\s+than)\b/i.exec(source);
      if (replacement) {
        const before = Object.keys(projectTerms).filter((kind) => projectTerms[kind].test(source.slice(0, replacement.index)));
        const after = Object.keys(projectTerms).filter((kind) => projectTerms[kind].test(source.slice(replacement.index + replacement[0].length)));
        if (before.length === 1 && after.length) { current = before[0]; continue; }
      }
      const replaceWith = /\breplace\b.*?\bwith\b/i.exec(source);
      if (replaceWith) {
        const after = Object.keys(projectTerms).filter((kind) => projectTerms[kind].test(source.slice(replaceWith.index + replaceWith[0].length)));
        if (after.length === 1) current = after[0];
      }
    }
    return current;
  }
  const contentWords = /\b(?:content|copy|text|photos?|photography|images?|assets?|logo|branding|menu)\b/i;
  const styleReference = /https?:\/\/[^\s,;]+|\b(?:brand|design) guidelines\b/i;

  const projectCopy = {
    mobile: {
      core_features: ["App features", "Which features are essential for the first app release?"],
      design_style: ["App design direction", "What visual style or design reference should the app follow?"],
      content_owner: ["Content and assets", "Who will provide the app copy, images, and other assets?"],
    },
    branding: {
      core_features: ["Brand assets", "Which brand assets are needed: logo, colours, typography, guidelines, or templates?"],
      design_style: ["Brand personality and style", "What brand personality and visual direction should the identity convey?"],
      content_owner: ["Existing brand materials", "Who will provide existing brand materials, copy, and reference assets?"],
      usage: ["Brand usage", "Where will the identity be used: digital, print, packaging, signage, or social media?"],
    },
  };
  const ruleFor = (field, project) => {
    const rule = rules[field];
    const [label, question] = projectCopy[project]?.[field] || [rule.label, rule.question];
    return { ...rule, label, question };
  };

  function matches(field, text) {
    const pattern = new RegExp(rules[field].pattern, "gi");
    return [...text.matchAll(pattern)].filter((match) => {
      if (field === "core_features") {
        const statement = sentenceAt(text, match.index, match.index + match[0].length);
        // Do not duplicate a bare "create a website" deliverable as a feature.
        if (/^\s*(?:we\s+)?(?:need|want|build|create|develop|design)\s+(?:a|an|the)\s+(?:[\w-]+\s+){0,3}(?:website|web app|app|application|platform|system)\s*[.!]?$/i.test(statement) &&
            !/\b(?:with|including|includes?|features?|functionality)\b/i.test(statement)) return false;
      }
      if (field === "content_owner") {
        if (!contentWords.test(match[0])) return false;
        const statement = sentenceAt(text, match.index, match.index + match[0].length);
        // Supplying photographs/assets is not the same as taking responsibility
        // for writing the site's copy. Keep asset-only statements out of this field.
        if (/\b(?:photos?|photography|images?)\b/i.test(match[0]) &&
            !/\b(?:content|copy|written text|website text|descriptions?|menu text)\b/i.test(match[0]) &&
            /\bnot sure who will (?:write|prepare|create)\b/i.test(text)) return false;
      }
      if (field === "deliverable") {
        const beforeMatch = text.slice(0, match.index);
        const marks = [".", "!", "?", ";", "\n"];
        const clauseStart = Math.max(...marks.map((mark) => text.lastIndexOf(mark, match.index - 1))) + 1;
        const beforeInClause = text.slice(clauseStart, match.index);
        const afterMatch = text.slice(match.index + match[0].length);
        if (/^\s+(?:content|copy|text)\b/i.test(afterMatch)) return false;
        if (["website", "web site"].includes(normalize(match[0])) &&
            /^\s+(?:should|must|does|is)\b/i.test(afterMatch) &&
            !/\b(?:need|want|build|create|design|develop|deliver|make|require)\b/i.test(beforeInClause)) return false;
        if (/\bnot\s*$/i.test(beforeInClause) ||
            /\b(?:do|does|did|will|would|should)\s+not\s+(?:need|want|require|include|contain|have|use|support|offer)\s+(?:(?:a|an|the|any)\s+)?(?:[\w'-]+\s+){0,3}$/i.test(beforeInClause) ||
            /\b(?:no|without|exclude|excluded|excluding)\s+(?:(?:a|an|the|any)\s+)?(?:[\w'-]+\s+){0,2}$/i.test(beforeInClause)) return false;
        // "mobile app instead of a website" rejects website; it does not request both.
        if (/\b(?:instead of|rather than|replace)\s+(?:a|an|the)?\s*$/i.test(beforeMatch)) return false;
        // A generic "application" in "food delivery application" is not a
        // sufficiently specific deliverable. Require an explicit action directly
        // before generic app/application wording, matching the backend guard.
        if (["app", "application"].includes(normalize(match[0])) && normalize(text) !== normalize(match[0]) &&
            !/\b(?:need|want|create|design|build|deliver|produce|make)\s+(?:a |an |the )?$/i.test(beforeMatch)) return false;
        if (normalize(match[0]) === "logo" && normalize(text) !== "logo") {
          return /\b(?:need|want|create|design|build|deliver|produce|make)\s+(?:a |an |the )?$/i.test(beforeMatch);
        }
      }
      return true;
    });
  }

  function sentenceAt(source, start, end) {
    const marks = [".", "!", "?", ";", "\n"];
    const left = Math.max(...marks.map((mark) => source.lastIndexOf(mark, start - 1))) + 1;
    const ends = marks.map((mark) => source.indexOf(mark, end)).filter((index) => index >= 0);
    return source.slice(left, ends.length ? Math.min(...ends) : source.length);
  }

  function mergeFeatureValues(previous, incoming) {
    const values = previous.split("; ").map((value) => value.trim()).filter(Boolean);
    for (const candidate of incoming.split("; ").map((value) => value.trim()).filter(Boolean)) {
      const candidateWords = new Set(normalize(candidate).split(" "));
      const index = values.findIndex((existing) => {
        const existingWords = new Set(normalize(existing).split(" "));
        return [...existingWords].every((word) => candidateWords.has(word)) ||
          [...candidateWords].every((word) => existingWords.has(word));
      });
      if (index < 0) values.push(candidate);
      else if (candidateWords.size > new Set(normalize(values[index]).split(" ")).size) values[index] = candidate;
    }
    return values.join("; ");
  }

  function comparable(field, value) {
    value = normalize(value).replace(/,/g, "");
    const words = { one: "1", two: "2", three: "3", four: "4", five: "5", six: "6", seven: "7", eight: "8", nine: "9", ten: "10", twelve: "12" };
    if (["launch_date", "page_count"].includes(field)) {
      for (const [word, number] of Object.entries(words)) value = value.replace(new RegExp(`\\b${word}\\b`, "g"), number);
    }
    if (field === "budget") value = value.replace(/(\d+(?:\.\d+)?)k\b/g, (_, n) => String(Math.trunc(Number(n) * 1000))).replace(/ /g, "");
    return value;
  }

  function audit(source, origin, fields, project) {
    const results = {};
    for (const field of fields) {
      const rule = ruleFor(field, project);
      const found = matches(field, source).slice(0, 100);
      if (!found.length) continue;
      const evidence = [], values = [], issues = [];
      for (const match of found) {
        const quote = match[0].trim();
        if (!quote || quote.length > 500) continue;
        const start = source.indexOf(quote);
        const sentence = sentenceAt(source, start, start + quote.length);
        const deferredFeature = field === "core_features" &&
          /\b(?:may|might)\s+add\b/i.test(sentence) &&
          /\b(?:later|in the future|future release|phase two|phase 2)\b/i.test(sentence);
        if (deferredFeature) {
          evidence.push({ quote, source: origin });
          continue;
        }
        if (rule.context && !new RegExp(rule.context, "i").test(sentence)) issues.push("The surrounding text does not establish this field.");
        else if (/\b(?:maybe|perhaps|might|may|not|no|without|remove|cancel|exclude|don['’]t|undecided|either)\b/i.test(sentence)) issues.push("The surrounding statement is tentative or negated.");
        else if (sentence.trim().endsWith("?") || /^\s*(?:can you|could you|would you|will you|do you|did you|what|which|who|where|when|how|should we)\b/i.test(sentence)) issues.push("This is a question, not a confirmed client requirement.");
        else if (field === "design_style" && !styleReference.test(quote) &&
          !/\b(?:need|want|require|request|looking for|would like|build|create|design|develop)\s+(?:a|an|the)\s+(?:modern|minimalist|minimal|sleek|clean|bold|elegant|beautiful|friendly|professional|playful|luxury|traditional|simple)\b.{0,100}\b(?:website|site|web app|application|mobile app|platform|portal|dashboard|store|product)\b/i.test(sentence)) {
          issues.push("A style adjective needs a concrete reference or an explicit design decision.");
        }
        if (!evidence.some((entry) => entry.quote === quote)) evidence.push({ quote, source: origin });
        if (!values.includes(quote)) {
          if (field === "deliverable") {
            const words = new Set(normalize(quote).split(" "));
            if ([...values].some((value) => [...words].every((word) => normalize(value).split(" ").includes(word)))) continue;
            for (let i = values.length - 1; i >= 0; i--) {
              if (normalize(values[i]).split(" ").every((word) => words.has(word))) values.splice(i, 1);
            }
          }
          values.push(quote);
        }
      }
      if (!values.length) continue;
      const distinctValues = [...new Set(values.map((value) => comparable(field, value)))];
      const deliverableConflict = field === "deliverable" && distinctValues.some((value, index) =>
        distinctValues.slice(index + 1).some((other) => {
          const first = new Set(value.split(" "));
          const second = new Set(other.split(" "));
          return ![...first].every((word) => second.has(word)) &&
            ![...second].every((word) => first.has(word));
        }));
      const conflict = deliverableConflict ||
        (["launch_date", "budget", "page_count"].includes(field) && distinctValues.length > 1);
      const reason = conflict ? "Different values were mentioned. Confirm which one applies." : (issues[0] || "");
      const question = conflict && field === "launch_date" ? `Which launch window should we use: ${values.join(" or ")}?` : (reason ? rule.question : "");
      results[field] = { state: conflict || issues.length ? "unclear" : "confirmed", item: {
        field, label: rule.label, value: values.join("; "), evidence, reason, question, priority: rule.priority, reviewed: false, conflict,
        verification: conflict || issues.length ? "unsupported" : "supported",
      } };
    }
    return results;
  }

  function analyse(body) {
    const sources = [body.client_text || "", ...(body.prior_replies || []), body.reply_text || ""];
    const project = inferProjectType(sources, body.project_type || "web"), fields = templates[project];
    if (!fields || !body.client_text?.trim()) throw new Error("Choose a project type and enter a client message.");
    const initial = audit(body.client_text, "client", fields, project);
    const latest = { ...initial };
    function applyReply(text) {
      const updates = audit(text, "reply", fields, project);
      for (const [field, entry] of Object.entries(updates)) {
        const previous = latest[field];
        if (["core_features", "content_owner"].includes(field) && entry.state === "confirmed" && previous?.state === "confirmed") {
          entry.item.value = field === "core_features"
            ? mergeFeatureValues(previous.item.value, entry.item.value)
            : [...new Set((previous.item.value + "; " + entry.item.value).split("; "))].join("; ");
          const quotes = [...previous.item.evidence, ...entry.item.evidence];
          entry.item.evidence = quotes.filter((quote, index) => quotes.findIndex((q) => q.quote === quote.quote && q.source === quote.source) === index);
        } else if (field === "deliverable" && entry.state === "confirmed" && previous) {
          // "MVP" narrows the scope of an already identified product; it does not
          // replace the product's domain or create a competing deliverable.
          const isMvpQualifier = normalize(entry.item.value) === "mvp" &&
            /\b(?:app|application|website|web app|web application)\b/i.test(previous.item.value);
          if (isMvpQualifier) {
            const baseValue = previous.item.value.replace(/^(?:a|an|the)\s+/i, "");
            entry.item.value = /^mvp\b/i.test(baseValue) ? baseValue : `MVP ${baseValue}`;
            entry.item.evidence = [
              ...previous.item.evidence.map((item) => ({ ...item, active: true })),
              ...entry.item.evidence,
            ];
            entry.item.conflict = false;
            entry.item.verification = "supported";
            entry.item.reason = "The MVP reply clarifies the scope of the existing deliverable.";
            entry.item.question = "";
          } else {
          const oldWords = normalize(previous.item.value).split(" ");
          const newWords = normalize(entry.item.value).split(" ");
          const oldIsMoreSpecific = oldWords.length >= newWords.length && newWords.every((word) => oldWords.includes(word));
          const newIsMoreSpecific = newWords.length > oldWords.length && oldWords.every((word) => newWords.includes(word));
          // Treat the previous deliverable as a comparison target when the client
          // explicitly replaces it (for example, "mobile app instead of a website").
          const priorValue = normalize(previous.item.value);
          const normalizedReply = normalize(text);
          const replacesPrior = [
            `instead of ${priorValue}`, `instead of a ${priorValue}`, `instead of an ${priorValue}`,
            `rather than ${priorValue}`, `rather than a ${priorValue}`, `rather than an ${priorValue}`,
            `replace ${priorValue}`, `replace the ${priorValue}`,
          ].some((phrase) => normalizedReply.includes(phrase));
          if (replacesPrior) {
            entry.item.value = entry.item.value.split("; ").filter((value) => normalize(value) !== priorValue).join("; ");
            entry.item.evidence = entry.item.evidence.filter((item) => normalize(item.quote) !== priorValue);
          }
          const newDeliverableWords = normalize(entry.item.value).split(" ");
          const hasSupersededEvidence = previous.item.evidence.some((item) => item.active === false);
          const explicitlyResolves = (hasSupersededEvidence || previous.item.conflict) &&
            /(?:actually|finally|confirmed|agreed|decided|correction|corrected|updated|change|instead|use|settled)/i.test(text);
          if (replacesPrior) {
            // An explicit "X instead of Y" is a replacement, not an unresolved conflict.
            // Keep the client's new choice active and mark the superseded evidence inactive.
            entry.state = "confirmed";
            entry.item.evidence = [
              ...previous.item.evidence.map((item) => ({ ...item, active: false })),
              ...entry.item.evidence,
            ];
            entry.item.conflict = false;
            entry.item.verification = "supported";
            entry.item.reason = "";
            entry.item.question = "";
          } else if (explicitlyResolves) {
            entry.item.evidence = [
              ...previous.item.evidence.map((item) => ({ ...item, active: false })),
              ...entry.item.evidence,
            ];
            entry.item.conflict = false;
          } else {
            entry.item.evidence = [...previous.item.evidence, ...entry.item.evidence];
            if (previous.state === "confirmed" && oldIsMoreSpecific) {
              entry.item.value = previous.item.value;
            } else if (!newIsMoreSpecific || (previous.item.conflict && !explicitlyResolves)) {
              entry.state = "unclear";
              entry.item.value = previous.item.value + "; " + entry.item.value;
              entry.item.conflict = true;
              entry.item.verification = "unsupported";
              entry.item.reason = "The source contains conflicting deliverable statements. Ask the client which applies.";
              entry.item.question = "Which deliverable should we use?";
            }
          }
          }
        } else if (previous) {
          const additive = ["core_features", "content_owner"].includes(field);
          const oldValue = comparable(field, previous.item.value);
          const newValue = comparable(field, entry.item.value);
          const same = oldValue === newValue;
          const explicit = /(?:actually|finally|confirmed|agreed|decided|correction|corrected|updated|change|instead|use|settled)/i.test(text);
          const oldEvidence = previous.item.evidence || [];
          const newEvidence = entry.item.evidence || [];
          const mergeEvidence = (first, second) => {
            const all = [...first, ...second];
            return all.filter((item, index) => all.findIndex((other) =>
              other.quote === item.quote && other.source === item.source) === index);
          };
          const resolves = entry.state === "confirmed" &&
            ((!additive && (explicit || previous.item.conflict || previous.state === "unclear")) ||
             (additive && previous.item.conflict && explicit));
          if (resolves) {
            entry.item.evidence = mergeEvidence(
              oldEvidence.map((item) => ({ ...item, active: false })),
              newEvidence.map((item) => ({ ...item, active: true })),
            );
            entry.item.conflict = false;
            entry.item.verification = "supported";
            entry.item.reason = "";
            entry.item.question = "";
          } else if (additive && previous.state === "confirmed" && entry.state === "confirmed") {
            entry.item.value = [...new Set((previous.item.value + "; " + entry.item.value).split("; "))].join("; ");
            entry.item.evidence = mergeEvidence(
              oldEvidence.map((item) => ({ ...item, active: true })),
              newEvidence.map((item) => ({ ...item, active: true })),
            );
          } else {
            const conflict = previous.item.conflict || entry.item.conflict ||
              (previous.state === "confirmed" && entry.state === "confirmed" && !same);
            const evidence = mergeEvidence(
              oldEvidence.map((item) => ({ ...item, active: true })),
              newEvidence.map((item) => ({ ...item, active: true })),
            );
            if (conflict) {
              entry.state = "unclear";
              entry.item.value = [...new Set((previous.item.value + "; " + entry.item.value).split("; "))].join("; ");
              entry.item.evidence = evidence;
              entry.item.conflict = true;
              entry.item.verification = "unsupported";
              entry.item.reason = "The source contains conflicting statements. Ask the client which applies.";
              entry.item.question = field === "launch_date"
                ? `Which launch window should we use: ${entry.item.value}?`
                : entry.item.question || "Which value should we use?";
            } else {
              entry.item.evidence = evidence;
            }
          }
        }
        latest[field] = entry;
      }
    }
    const prior = body.prior_replies || [], reply = body.reply_text || "";
    prior.forEach(applyReply);
    if (reply) applyReply(reply);
    for (const [field, value] of Object.entries(body.reviewed_fields || {})) {
      if (fields.includes(field) && value.trim()) latest[field] = { state: "confirmed", item: {
        field, label: ruleFor(field, project).label, value: value.trim(), evidence: [], reason: "", question: "", priority: ruleFor(field, project).priority, reviewed: true, conflict: false,
      } };
    }
    const groups = { confirmed: [], unclear: [], missing: [] }, changed = [];
    for (const field of fields) {
      const rule = ruleFor(field, project);
      const entry = latest[field] || { state: "missing", item: { field, label: rule.label, value: "", evidence: [],
        reason: "Not specified in the source.", question: rule.question, priority: rule.priority, reviewed: false, conflict: false, verification: "missing" } };
      groups[entry.state].push(entry.item);
      if ((reply || prior.length || Object.keys(body.reviewed_fields || {}).length) && entry.state === "confirmed" &&
          (!initial[field] || initial[field].state !== "confirmed" || initial[field].item.value !== entry.item.value)) changed.push(field);
    }
    const deliverableUnresolved = groups.unclear.some((item) => item.field === "deliverable") ||
      groups.missing.some((item) => item.field === "deliverable");
    const questionItems = [...groups.unclear, ...groups.missing].filter((item) =>
      !deliverableUnresolved || item.field === "deliverable" || item.conflict
    );
    const questions = questionItems.map((item) => ({ field: item.field, text: item.question, priority: item.priority }));
    questions.sort((a, b) => a.priority - b.priority || fields.indexOf(a.field) - fields.indexOf(b.field));
    return { request_id: globalThis.crypto?.randomUUID?.() || `local-${Date.now()}`, project_type: project,
      client_text: body.client_text, reply_text: reply, prior_replies: prior, engine: "local",
      analysis: { readiness: { confirmed: groups.confirmed.length, total: fields.length }, ...groups, questions, changed_fields: changed } };
  }

  globalThis.BriefReadyLocal = { analyse, example: () => analyse({ client_text: example, project_type: "web" }) };
})();
