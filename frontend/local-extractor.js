// Offline analysis for opening the workspace as a static page or local file.
// The field patterns and templates are generated from the backend rules.
(function () {
  "use strict";
  const { rules, templates, optional_fields = [] } = globalThis.BriefReadyRules;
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
    if (field === "budget") {
      // Match amounts only when they are attached to an explicit budget/cost
      // label. This avoids losing currency amounts because of generated-rule
      // escaping differences between the Python and browser extractors.
      const labelled = /\b(?:budget|cost|costs|spend|spending|price|pricing|funding|allocate|allocated|cap|finance(?: department)?|financial(?: department)?)\b[^.!?;\n]{0,100}?((?:[$£€₹]\s*|(?:USD|GBP|EUR|INR|Rs\.?)\s*)?\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?(?:\s*(?:to|[-–—]|and)\s*(?:[$£€₹]\s*|(?:USD|GBP|EUR|INR|Rs\.?)\s*)?\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?)?)/gi;
      const recovered = [];
      for (const match of text.matchAll(labelled)) {
        const offset = match.index + match[0].lastIndexOf(match[1]);
        const prefix = match[0].slice(0, match[0].lastIndexOf(match[1]));
        const qualifier = /\baround\s*$/i.test(prefix) ? "around " : /\babout\s*$/i.test(prefix) ? "about " : /\bapproximately\s*$/i.test(prefix) ? "approximately " : /\bbetween\s*$/i.test(prefix) ? "between " : "";
        const value = qualifier + match[1];
        const synthetic = [value];
        synthetic.index = offset;
        recovered.push(synthetic);
      }
      return recovered;
    }
    const pattern = new RegExp(rules[field].pattern, "gi");
    return [...text.matchAll(pattern)].filter((match) => {
      if (field === "core_features" && /\bpayments?\b/i.test(match[0])) {
        const clause = sentenceAt(text, match.index, match.index + match[0].length);
        if (/\bnot sure\b[\s\S]{0,180}\bpayments?\b[\s\S]{0,180}\b(?:website|WhatsApp)\b[\s\S]{0,100}\bor\b/i.test(clause)) return false;
        if (/^\s+(?:methods?|options?)\b/i.test(text.slice(match.index + match[0].length))) return false;
      }
      if (field === "deliverable" && /^(?:website|web site)$/i.test(match[0])) {
        const clause = sentenceAt(text, match.index, match.index + match[0].length);
        if (/\bpayments?\b/i.test(clause) && /\bWhatsApp\b/i.test(clause) && /\bor\b/i.test(clause)) return false;
      }
      if (field === "core_features" && /WhatsApp/i.test(match[0])) return false;
      if (field === "content_owner" && !contentWords.test(match[0])) return false;
      if (field === "deliverable") {
        const beforeMatch = text.slice(0, match.index);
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
    const values = [];
    const clean = (value) => normalize(value).replace(/^(?:a|an|the)\s+/, "");
    for (const candidate of (previous + "; " + incoming).split("; ").map((value) => value.trim()).filter(Boolean)) {
      const candidateWords = new Set(clean(candidate).split(" "));
      const index = values.findIndex((existing) => {
        const existingWords = new Set(clean(existing).split(" "));
        return [...existingWords].every((word) => candidateWords.has(word)) ||
          [...candidateWords].every((word) => existingWords.has(word));
      });
      if (index < 0) values.push(candidate);
      else if (candidateWords.size > new Set(clean(values[index]).split(" ")).size) values[index] = candidate;
    }
    return values.join("; ");
  }

  function sameFeature(first, second) {
    const clean = (value) => normalize(value).replace(/^(?:a|an|the)\s+/, "");
    return clean(first) === clean(second);
  }

  function comparable(field, value) {
    value = normalize(value).replace(/,/g, "").replace(/[ ,;:]+$/g, "");
    const words = { one: "1", two: "2", three: "3", four: "4", five: "5", six: "6", seven: "7", eight: "8", nine: "9", ten: "10", twelve: "12" };
    if (["launch_date", "page_count"].includes(field)) {
      for (const [word, number] of Object.entries(words)) value = value.replace(new RegExp(`\b${word}\b`, "g"), number);
    }
    if (field === "budget") value = value.replace(/(\d+(?:\.\d+)?)k\b/g, (_, n) => String(Math.trunc(Number(n) * 1000))).replace(/ /g, "");
    return value;
  }

  function audit(source, origin, fields, project) {
    const results = {};
    for (const field of fields) {
      const rule = ruleFor(field, project);
      let found = matches(field, source).slice(0, 100);
      if (field === "launch_date") {
        const extension = source.match(/\b(?:extend|extended|move|moved|push|pushed)\b.{0,55}\b(?:deadline|launch|delivery)\b[\s\S]{0,35}?((?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve)\s+(?:business\s+)?(?:days?|weeks?|months?))\b|\b(?:deadline|launch|delivery)\b.{0,35}\b(?:extend|extended|move|moved|push|pushed)\b[\s\S]{0,35}?((?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve)\s+(?:business\s+)?(?:days?|weeks?|months?))\b/i);
        const extendedValue = extension && (extension[1] || extension[2]);
        if (extendedValue) {
          const start = source.indexOf(extendedValue);
          const synthetic = [extendedValue];
          synthetic.index = start;
          found = [synthetic];
        }
      }
      if (field === "payment_channel") {
        const undecided = source.match(/\bnot sure\b[\s\S]{0,120}\bpayments?\b[\s\S]{0,120}\b(?:on|through|via)\s+(?:the\s+)?website\b[\s\S]{0,80}\bor\b[\s\S]{0,40}\bWhatsApp\b/i);
        const explicit = source.match(/payments?\s+(?:should\s+be\s+)?(?:processed|made|taken)\s+(?:on|through|via)\s+(?:the\s+)?(website|WhatsApp)\b/i);
        if (undecided) {
          const synthetic = ["website or through WhatsApp"];
          synthetic.index = undecided.index;
          found = [synthetic];
        } else if (explicit) {
          const synthetic = [explicit[1]];
          synthetic.index = explicit.index;
          found = [synthetic];
        }
      }
      if (!found.length) continue;
      const evidence = [], values = [], issues = [];
      for (const match of found) {
        const value = match[0].trim().replace(field === "budget" ? /[ ,;:]+$/g : /$^/, "");
        if (!value || value.length > 500) continue;
        const sentence = sentenceAt(source, match.index, match.index + match[0].length).trim();
        // Audit only the clause containing this candidate. A later "but I'm not
        // sure..." must not downgrade an earlier, independently requested feature.
        const clause = (sentence.split(/\s+but\s+/i).find((part) =>
          part.toLowerCase().includes(value.toLowerCase())) || sentence).trim();
        let issue = "";
        if (rule.context && !new RegExp(rule.context, "i").test(clause)) {
          issue = "The surrounding text does not establish this field.";
        } else if (field === "launch_date" && /^(?:soon|asap|as soon as possible|urgently)$/i.test(value)) {
          issue = "The client gave a vague timing preference, not a usable launch date.";
        } else if (field === "design_style" && /\b(?:not decided on|have not decided on|haven't decided on)\s+(?:the\s+)?design\b/i.test(value)) {
          issue = "The client has not decided on the design direction yet.";
        } else if (!(field === "content_owner" && /\b(?:already have|currently have|existing)\b/i.test(clause)) &&
          /\b(?:maybe|perhaps|might|not sure|no|without|remove|cancel|exclude|don't|undecided|either)\b/i.test(clause)) {
          issue = "This specific requirement is tentative or negated.";
        } else if (sentence.endsWith("?") ||
          /^\s*(?:can you|could you|would you|will you|do you|did you|what|which|who|where|when|how|should we)\b/i.test(clause)) {
          issue = "This is a question, not a confirmed client requirement.";
        } else if (field === "deferred_scope") {
          issue = "The client has postponed advanced features but has not identified which features are deferred.";
        } else if (field === "design_style" && !styleReference.test(value) &&
          !/\b(?:suggest|prefer|please use|follow|choose|go with)\b/i.test(clause)) {
          issue = "A style adjective needs an explicit client preference or design reference.";
        }

        if (issue && !issues.includes(issue)) issues.push(issue);
        if (!evidence.some((entry) => entry.value === value && entry.quote === sentence)) {
          const paymentChoiceIsSourceSupported = field === "payment_channel" &&
            /\bnot sure\b[\s\S]{0,180}\bpayments?\b[\s\S]{0,180}\b(?:website|WhatsApp)\b[\s\S]{0,100}\bor\b/i.test(sentence);
          evidence.push({
            quote: sentence, statement: sentence, value, source: origin,
            supported: !issue || field === "deferred_scope" || (field === "design_style" && /not decided|haven't decided/i.test(value)) || paymentChoiceIsSourceSupported,
          });
        }
        if (!values.includes(value)) {
          if (field === "deliverable") {
            const words = new Set(normalize(value).split(" "));
            if ([...values].some((existing) => [...words].every((word) => normalize(existing).split(" ").includes(word)))) continue;
            for (let i = values.length - 1; i >= 0; i--) {
              if (normalize(values[i]).split(" ").every((word) => words.has(word))) values.splice(i, 1);
            }
          }
          values.push(value);
        }
      }
      if (field === "budget") {
        const supportedAmounts = [...new Set(evidence.filter((entry) => entry.supported).map((entry) => entry.value))];
        if (supportedAmounts.length) {
          values.splice(0, values.length, ...supportedAmounts);
          issues.length = 0;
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
      const question = conflict && field === "launch_date"
        ? "Which launch window should we use: " + values.join(" or ") + "?"
        : (reason ? rule.question : "");
      results[field] = { state: conflict || issues.length ? "unclear" : "confirmed", item: {
        field, label: rule.label, value: field === "design_style" ? values.join(" and ") : field === "core_features" ? mergeFeatureValues("", values.join("; ")) : values.join("; "), evidence, reason, question,
        priority: rule.priority, reviewed: false, conflict, required: !optional_fields.includes(field),
        verification: evidence.length && evidence.every((entry) => entry.supported) ? "supported" : "unsupported",
      } };
    }
    return results;
  }

  function analyse(body) {
    const sources = [body.client_text || "", ...(body.prior_replies || []), body.reply_text || ""];
    const project = inferProjectType(sources, body.project_type || "web"), fields = [...templates[project], ...optional_fields];
    if (!fields || !body.client_text?.trim()) throw new Error("Choose a project type and enter a client message.");
    const initial = audit(body.client_text, "client", fields, project);
    const latest = { ...initial };
    function applyReply(text) {
      const updates = audit(text, "reply", fields, project);
      for (const [field, entry] of Object.entries(updates)) {
        const previous = latest[field];
        if (field === "payment_channel" && entry.state === "confirmed") {
          const selectedChannel = entry.item.value.match(/\b(website|WhatsApp)\b/i);
          if (selectedChannel) entry.item.value = selectedChannel[1];
        }
        if (["payment_channel", "design_style", "launch_date"].includes(field) && entry.state === "confirmed" && previous?.state === "unclear") {
          entry.item.evidence = [
            ...previous.item.evidence.map((item) => ({ ...item, active: false })),
            ...entry.item.evidence,
          ];
          entry.item.conflict = false;
          entry.item.verification = "supported";
          entry.item.reason = "";
          entry.item.question = "";
        } else if (["core_features", "content_owner", "existing_assets"].includes(field) && entry.state === "confirmed" && previous?.state === "confirmed") {
          entry.item.value = field === "core_features"
            ? mergeFeatureValues(previous.item.value, entry.item.value)
            : [...new Set((previous.item.value + "; " + entry.item.value).split("; "))].join("; ");
          const quotes = [...previous.item.evidence, ...entry.item.evidence];
          entry.item.evidence = quotes.filter((quote, index) => quotes.findIndex((q) => q.quote === quote.quote && q.source === quote.source) === index);
        } else if (field === "deliverable" && entry.state === "confirmed" && previous) {
          const isMvpModifier = /^mvp(?: (?:web|mobile) app)?$/i.test(normalize(entry.item.value));
          if (isMvpModifier && previous.state === "confirmed") {
            // MVP describes the first release scope; it does not replace the named product.
            entry.item.value = previous.item.value.toLowerCase().includes("mvp") ? previous.item.value : previous.item.value + " MVP";
            entry.item.evidence = [...previous.item.evidence, ...entry.item.evidence];
            entry.item.conflict = false;
            entry.item.verification = "supported";
            entry.item.reason = "";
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
            /(?:actually|final(?:ly|ized)?|confirmed|agreed|decided|correction|corrected|updated|change|instead|use|settled)/i.test(text);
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
          const explicit = /(?:actually|final(?:ly|ized)?|confirmed|agreed|decided|correction|corrected|updated|change|instead|use|settled|extend(?:ed|s)?)/i.test(text);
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
      if (!latest[field] && optional_fields.includes(field) && !["design_reference", "deferred_scope"].includes(field)) continue;
      const rule = ruleFor(field, project);
      const entry = latest[field] || { state: "missing", item: { field, label: rule.label, value: "", evidence: [],
        reason: "Not specified in the source.", question: rule.question, priority: rule.priority, reviewed: false, conflict: false, verification: "missing", required: !optional_fields.includes(field) } };
      groups[entry.state].push(entry.item);
      if ((reply || prior.length || Object.keys(body.reviewed_fields || {}).length) && entry.state === "confirmed" &&
          (!initial[field] || initial[field].state !== "confirmed" || initial[field].item.value !== entry.item.value)) changed.push(field);
    }
    const deliverableUnresolved = groups.unclear.some((item) => item.field === "deliverable") ||
      groups.missing.some((item) => item.field === "deliverable");
    const unresolved = [...groups.unclear, ...groups.missing.filter((item) => item.required !== false)];
    const questionItems = deliverableUnresolved
      ? unresolved.filter((item) => item.field === "deliverable")
      : unresolved;
    const questions = questionItems.map((item) => ({ field: item.field, text: item.question, priority: item.priority }));
    const ownerSource = sources.join(" ");
    if (/\b(?:already have|currently have|existing)\b[^.!?]{0,50}\blogo\b/i.test(ownerSource) &&
        !/\b(?:copy|content|photos?|images?|descriptions?)\b/i.test(ownerSource)) {
      const existingQuestion = questions.find((question) => question.field === "content_owner");
      if (existingQuestion) {
        existingQuestion.text = "Will you provide the product photos and descriptions, or should we create them?";
      } else {
        questions.push({
          field: "content_owner",
          text: "Will you provide the product photos and descriptions, or should we create them?",
          priority: ruleFor("content_owner", project).priority,
        });
      }
    }
    questions.sort((a, b) => a.priority - b.priority || fields.indexOf(a.field) - fields.indexOf(b.field));
    return { request_id: globalThis.crypto?.randomUUID?.() || `local-${Date.now()}`, project_type: project,
      client_text: body.client_text, reply_text: reply, prior_replies: prior, engine: "local",
      analysis: { readiness: {
        confirmed: groups.confirmed.filter((item) => item.required !== false).length,
        unclear: groups.unclear.filter((item) => item.required !== false).length,
        missing: groups.missing.filter((item) => item.required !== false).length,
        total: templates[project].length,
        percentage: Math.round(100 * groups.confirmed.filter((item) => item.required !== false).length / templates[project].length * 10) / 10,
      }, ...groups, questions, changed_fields: changed } };
  }

  globalThis.BriefReadyLocal = { analyse, example: () => analyse({ client_text: example, project_type: "web" }) };
})();
