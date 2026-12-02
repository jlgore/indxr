"""
Index linter - validates tags for case consistency, spelling, and grouping.

Catches issues before PDF generation:
  - Case inconsistencies (#PEST vs #pest)
  - Misspelled words in tags (#execellence, #communciations)
  - Tag family clustering (#security-metrics, #security-metrics-example, ...)
  - Duplicate/near-duplicate tags
"""

import re
import sys
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set, Tuple, Optional

# ---------------------------------------------------------------------------
# Minimal spellcheck - no external deps required
# We ship a curated wordlist plus domain-specific allow list.
# If pyspellchecker is installed we use it for suggestions; otherwise we
# just flag unknown words.
# ---------------------------------------------------------------------------

try:
    from spellchecker import SpellChecker
    _HAS_SPELLCHECKER = True
except ImportError:
    _HAS_SPELLCHECKER = False


# Domain words that are valid but won't appear in a dictionary
DOMAIN_ALLOW: Set[str] = {
    # Cybersecurity / infosec
    "acls", "acsc", "aicpa", "ale", "aro", "asd", "aup", "bsimm",
    "capex", "ccpa", "cdto", "cert", "cfi", "cfpb", "chro", "cicd",
    "cimm", "cio", "ciso", "cis", "cmmi", "cobit", "copq", "cppa", "cpra",
    "cro", "csc", "csf", "csirt", "cti", "cve", "cves", "cvss",
    "c2m2", "dbir", "ddos",
    "dettact", "dkim", "dlp", "dls", "dmarc", "dora", "dpo", "dprc",
    "dpwp", "drp", "dss", "edr", "enisa", "epa", "erm", "esg", "esrmo",
    "etp", "etps", "fcra", "fedramp", "ferc", "fisma", "fpi",
    "ftc", "gdpr", "giac", "glba", "gpea", "gpra", "grc", "gsec", "gcih",
    "hbdi", "herrmann", "hids", "hipaa", "hitech", "hitl", "htb",
    "iac", "ics", "ids", "ioc", "iocs", "ips", "isac", "isaca",
    "isms", "isf", "itar",
    "ivar", "jacobson", "jndi", "kpi", "kpis", "kpmg", "kri", "kql",
    "ldap", "llm", "ldr", "ldr510", "log4shell", "mdm", "mfa",
    "mitre", "mssql",
    "nac", "nerc", "ngfw", "nids", "nis", "nis2", "nist", "nps",
    "nydfs", "occ", "oidc", "opensamm", "opex", "owasp", "panos",
    "paq", "pcaob", "pci", "pentest", "pestle", "phi", "pii",
    "pmi", "poc", "priv", "pwc", "qra", "qwl", "rag", "ras",
    "rbac", "rfc", "rmf", "rsac", "saas", "scf", "sdlc", "sec",
    "sei", "siem", "sig", "sipoc", "sla", "sle", "smb", "soc",
    "soc2", "sox", "spf", "spi", "ssae", "sso", "ssrf", "stix",
    "stuxnet", "swot",
    "taxii", "tls", "toc", "tsca", "ttp", "ttps", "usp", "veris",
    "vcdb", "vpn", "waf", "wfh", "xss", "yaml", "zscaler",
    # Government / regulatory acronyms
    "bbc", "cfr", "dhs", "faa", "fbi", "fda", "hhs", "ict", "nasa",
    "nfl", "nsa", "prc", "tsc", "usps",
    # Common executive/role acronyms
    "ceo", "cfo", "cso", "cto",
    # Tools / products / proper nouns that appear as tags
    "accellion", "acis", "airbnb", "akamai", "amgen", "awtrix",
    "azuread",
    "biomedlm", "bloomberg", "caremark", "cardputer", "chatgpt",
    "cl0p", "clop", "cloudflare", "cloudtrail", "cloudwatch",
    "covid", "cyber42", "deloitte", "dettact", "ed448", "emet",
    "equifax", "fargate", "fin11", "gartner", "gemini", "genai",
    "github", "godot", "goanywhere", "gophish", "gpt", "intune",
    "ipremier", "kubernetes", "lemurloot", "log4shell", "lyft",
    "mandiant",
    "meshtastic", "midjourney", "moveit", "netflow", "neomam",
    "neuraCache", "nordstrom", "obsidian", "openai", "openwall",
    "panos", "pharmaco", "pixar", "ponemon", "postgresql", "pulumi",
    "ryanair", "schrems", "sharepoint", "snapchat", "solarwinds",
    "splunk", "statechery", "steple", "stepe", "stockpickr",
    "stubhub", "tailpipe", "taser", "terraform", "thunderbolt",
    "thunderprint", "uber", "ubiquiti", "valgrind", "vectorize",
    "vmware", "warioware", "xenophon", "xzutils",
    # Management / MBA lingo
    "abvs", "bundling", "unbundling", "freemium", "gemba",
    "hersey", "blanchard", "herzberg", "herzbergs", "kubler",
    "lencioni", "maslow", "mcgregor", "pestle", "sipoc",
    "tuckman", "tuckmans", "visioning",
    # People names (as tag fragments)
    "aguilar", "agosta", "albus", "altucher", "andreas", "ballmer",
    "barksdale", "blanco", "bunnel", "carnegie",
    "casse", "chesley", "christensen", "cloppert", "cornelius",
    "covey", "cresson", "deming", "dimon", "dew", "drucker",
    "dudley", "eubanks", "freund", "goethe", "greenlead", "grossman",
    "harrington", "headly", "hewitt", "humphery", "hutchins", "iger",
    "jaynie", "jia", "jigar", "kamkar", "katz", "kawasaki", "kumar",
    "lam", "langley", "lasse", "mcgregor", "nichelson", "nikola",
    "nutt", "oxley", "paller", "palo", "pentland", "perrin",
    "pescatore", "pierpont", "ponemon", "priestly", "samy",
    "sarbanes", "scholtes", "schultz", "sculley", "sinek",
    "sullenberger", "triplett", "tzu", "verne", "von", "voss",
    "weihrich", "welch", "whitmore", "wozniak", "zajonc",
    # Misc abbreviations / fragments valid in context
    "abvs", "alcr", "asr", "att", "auth", "cfg", "com", "config",
    "configs", "coa", "crypto", "csv", "ctx", "cyber", "debrief",
    "dep", "dept", "depts", "dev", "devops", "dns", "eea",
    "esc", "esx", "ey", "fs", "hw", "ic", "infographic", "infosec",
    "intro", "io", "ios", "iot", "ir", "iso", "iec", "jp", "json",
    "ksp", "kpn", "mgmt", "mgt", "nc", "nh", "ns", "occ",
    "onboarding", "org", "pdf", "pocs", "pre", "pwc", "ren", "roi",
    "rsac", "slas", "smb", "sns", "sp", "spc", "spoc", "sql", "sqli",
    "ssrs", "svc", "sw", "trans", "tsmc", "ui", "url", "usb", "vm",
    "vms", "vpns", "waf", "xls",
    # Real words pyspellchecker doesn't recognize
    "agentic", "analytics", "blackhat", "centre", "checkbox",
    "chroot", "cliches", "cybersecurity", "devel", "dissatisfiers",
    "dont", "emisoft", "exfiltration", "gvov", "gvpo", "hacktivist",
    "lockdown", "malware", "matic", "metadata", "millennials",
    "misconfiguration", "mitigations", "northway", "norming",
    "satisfiers", "scienter", "siloed", "smartphones", "solutioning",
    "strategize", "timelines", "transformative", "unsupportive",
    "wastewater", "weaponization", "weblogs",
    # Foreign words used in English contexts
    "faire", "laissez", "majeure", "quo",
    # Intentional version/code/grid identifiers
    "4x4", "aa22", "abcs", "acq", "pcs", "solarwinds123",
    # Regulatory directive shorthand and product/publication names
    "api", "cvs", "dpr", "eprivacy", "phrack", "univac",
    # Common tag words that are fine
    "lifecycle", "multi", "roadmap", "upskilling",
    # Numbers / version-ish stuff
    "10k",
    # Short words that spellcheckers sometimes miss
    "app", "apps", "bi", "ci", "dl", "hw", "ir", "ns", "os",
    "qa", "sw", "vm",
    # --- Network / defensive architecture vocabulary (SEC530 and similar) ---
    # Protocols, addressing, and network primitives
    "aead", "anycast", "aovpn", "bogon", "bogons", "bootp", "bssid",
    "darknet", "darknets", "dataplane", "decnet", "deauth", "dhcpv6",
    "ecdsa", "eigrp", "gratuitous", "isatap", "iscsi", "lanman", "ldaps",
    "loopback", "multicast", "nearlink", "netbios", "netflow", "pmtud",
    "pvlan", "pvlans", "radvd", "rdnss", "rspan", "sflow", "jflow",
    "subnet", "tacacs", "unicast", "vlans", "zigbee",
    # Platforms, OSes, hypervisors, containers
    "apparmor", "catos", "centos", "chroot", "hypervisor", "iptables",
    "journald", "namespaces", "podman", "redhat", "rhosp", "screenos",
    "seccomp", "selinux", "vcenter", "vmotion", "vsphere",
    # Detection / monitoring / logging stack
    "auditd", "beaconing", "capme", "corelight", "evebox", "fluentd",
    "kibana", "nxlog", "rsyslog", "sguil", "squert", "suricata", "sysmon",
    "winrm", "netsh", "secpol", "monlist", "ntpdc", "disablesid",
    "flowsets", "fprobe", "grapher", "iodef", "ruleset", "rulesets",
    # Vendors, products, and services
    "acunetix", "arcsight", "bigid", "bigip", "bitlocker", "broadcom",
    "clearpass", "cloudgen", "coldfusion", "delinea", "drupal", "fireeye",
    "fingerbank", "forgerock", "fortigate", "fortinet", "foxio",
    "guardium", "imperva", "intune", "invicti", "ivanti", "jboss",
    "menlo", "meraki", "modsec", "mysql", "netskope", "netwrix", "ngips",
    "nortel", "onedrive", "opentel", "opswat", "pfblocker", "pfsense",
    "prisma", "qradar", "qualys", "skyhigh", "sonicwall", "sophos",
    "sourcefire", "spirion", "symantec", "thinkst", "trellix", "varonis",
    "wordpress", "zimperium", "zscaler", "appletv", "smarttv", "gitlab",
    # Offensive tooling, malware, and campaign names
    "autopwn", "bluekeep", "dcept", "deceive", "dnstwist", "dridex",
    "fwknop", "gameover", "hping", "lolbas", "meterpreter", "muraena",
    "orangeworm", "seclists", "warberry", "yersinia", "weaponized",
    # Frameworks, models, and reference architectures
    "dariom", "miccmac", "purdue", "sabsa", "togaf", "ztaas",
    # Crypto
    "diffie", "hellman", "scrypt", "vigenere",
    # Tradecraft and general defensive terms
    "agentless", "aggregator", "blackholes", "blocklist", "botnet",
    "cleartext", "comint", "deduplication", "denylist", "exfil",
    "geolocation", "hardcoded", "homelab", "homegroup", "jumpbox",
    "osint", "pcaps", "preloading", "sigint", "spearphishing",
    "swappable", "unencrypted", "unmanaged", "untrusted", "whois",
    "whitepaper", "wireguard", "graphql", "captcha", "guids", "cipolicy",
    # Registries, orgs, and community sources
    "afrinic", "lacnic", "ahuacate", "bgpstream", "dshield", "esnet",
    "nccoe", "usenix", "undecillion",
    # People cited in this course material
    "baggett", "bakker", "bouman", "cheswick", "johannes", "marchany",
    "miessler", "ristic", "rumsfeld", "schwartau", "tappan", "ullrich",
    # Case-study / course-specific proper nouns
    "tyrell", "deckard",
    # Detection-rule keywords and analyst tooling
    "flowbits", "pysigma", "sigma", "snort", "zeek", "yara",
    # Process frameworks and analyst vocabulary
    "dmaic", "kanban", "forrester", "lookup", "virtualization", "shors",
    # Everyday sysadmin/developer vocabulary the dictionary still misses
    "admin", "filename", "hostname", "ifconfig", "regex", "rollout", "runtime",
    # Protocols, standards, and identity
    "https", "ipsec", "ipfix", "kerberos", "macsec", "oauth", "openid", "slaac",
    "syslog", "domainkey", "domainkeys", "entra",
    # Platforms, tooling, and registries
    "ansible", "apnic", "appsec", "firewire", "linkedin", "macos", "nginx",
}

# Words we KNOW are misspelled from the LDR514 indexes (caught manually)
# Maps misspelled -> likely correct
KNOWN_TYPOS: Dict[str, str] = {
    "execellence": "excellence",
    "communciations": "communications",
    "communciations": "communications",
    "cusotmers": "customers",
    "mangement": "management",
    "vulerability": "vulnerability",
    "statisfaction": "satisfaction",
    "satifsfaction": "satisfaction",
    "satifaction": "satisfaction",
    "stakeholer": "stakeholder",
    "busieness": "business",
    "ineffcient": "inefficient",
    "bureacracy": "bureaucracy",
    "distruption": "disruption",
    "contianment": "containment",
    "repsonse": "response",
    "fradulent": "fraudulent",
    "likelyhood": "likelihood",
    "threating": "threatening",
    "discrestion": "discretion",
    "accomodating": "accommodating",
    "persuation": "persuasion",
    "hierachy": "hierarchy",
    "favortism": "favoritism",
    "measureable": "measurable",
    "anomolies": "anomalies",
    "infrastrucutre": "infrastructure",
    "authenicate": "authenticate",
    "stategic": "strategic",
    "addresseble": "addressable",
    "miniturization": "miniaturization",
    "discrimintory": "discriminatory",
    "implemenation": "implementation",
    "instrucutre": "infrastructure",
    "lesiure": "leisure",
    "occurance": "occurrence",
    "compentencies": "competencies",
    "mangement": "management",
    "expecations": "expectations",
    "vulnerabilites": "vulnerabilities",
    "recruitement": "recruitment",
    "conferneces": "conferences",
    "regulatorions": "regulations",
    # Confirmed from the SEC530 indexes
    "adminsitrators": "administrators",
    "adverstisement": "advertisement",
    "anomolies": "anomalies",
    "appliations": "applications",
    "applicance": "appliance",
    "asserstion": "assertion",
    "associsated": "associated",
    "behaviorial": "behavioral",
    "bucekts": "buckets",
    "catagories": "categories",
    "cognative": "cognitive",
    "decieve": "deceive",
    "disassmbler": "disassembler",
    "enity": "entity",
    "enteprise": "enterprise",
    "fundementals": "fundamentals",
    "gratuitious": "gratuitous",
    "idenfitication": "identification",
    "implementiation": "implementation",
    "instrution": "instruction",
    "intrustion": "intrusion",
    "intrustions": "intrusions",
    "invitci": "invicti",
    "joannes": "johannes",
    "onedriv": "onedrive",
    "perdue": "purdue",
    "poisioning": "poisoning",
    "postive": "positive",
    "priviledge": "privilege",
    "priviledged": "privileged",
    "reconnassance": "reconnaissance",
    "removeable": "removable",
    "rumsfled": "rumsfeld",
    "secuirty": "security",
    "segmenation": "segmentation",
    "suircata": "suricata",
    "surcata": "suricata",
    "thinkist": "thinkst",
    "visibile": "visible",
    # Confirmed from the SEC503 indexes
    "authoritive": "authoritative",
    "hexademical": "hexadecimal",
    "psuedocode": "pseudocode",
    "secuirtyonion": "security-onion",
}


@dataclass
class LintIssue:
    """Single lint finding"""
    level: str        # "error", "warning", "info"
    category: str     # "spelling", "case", "family", "parse"
    tag: str
    message: str
    locations: List[str] = field(default_factory=list)  # "Book X, Page Y"

    def __str__(self):
        loc = "; ".join(self.locations[:3])
        if len(self.locations) > 3:
            loc += f" (+{len(self.locations) - 3} more)"
        return f"[{self.level.upper():7s}] [{self.category:8s}] {self.tag:40s}  {self.message}  ({loc})"


class IndexLinter:
    """Lint index markdown files for tag quality issues."""

    TAG_RE = re.compile(r'#([\w\-]+)')
    ENTRY_RE = re.compile(
        r'Book\s+(\d+),\s+Page\s+(\d+(?:-\d+)?),\s+Slide:\s+"([^"]+)"\s+(#[\w\-]+(?:\s+#[\w\-]+)*)'
    )

    def __init__(self, extra_allow: Optional[Set[str]] = None):
        self.allow = DOMAIN_ALLOW | (extra_allow or set())
        self.issues: List[LintIssue] = []

        # tag -> list of (original_case_tag, location_str)
        self._tag_occurrences: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
        # original case tag -> set of locations
        self._case_variants: Dict[str, Dict[str, List[str]]] = defaultdict(lambda: defaultdict(list))
        self._entry_count = 0
        self._file_count = 0

        if _HAS_SPELLCHECKER:
            self._spell = SpellChecker()
            self._spell.word_frequency.load_words(list(self.allow))
        else:
            self._spell = None

    # ------------------------------------------------------------------
    # Parsing
    # ------------------------------------------------------------------

    def ingest_file(self, filepath: str) -> int:
        """Parse a single index file, return number of entries found."""
        path = Path(filepath)
        content = path.read_text(encoding="utf-8")
        self._file_count += 1
        count = 0

        # Infer expected book number from filename or parent directory (e.g. "Book 2/Index.md")
        expected_book: Optional[str] = None
        for candidate in (path.name, path.parent.name):
            m_book = re.search(r'\bBook\s+(\d+)\b', candidate, re.IGNORECASE)
            if m_book:
                expected_book = m_book.group(1)
                break

        file_label = f"{path.parent.name}/{path.name}" if path.parent.name else path.name
        book_counts: Counter = Counter()
        book_mismatches: Dict[str, List[str]] = defaultdict(list)
        page_occurrences: Dict[Tuple[str, str], List[str]] = defaultdict(list)

        for line_num, raw_line in enumerate(content.splitlines(), 1):
            line = raw_line.strip()
            if not line or line.startswith("---") or re.match(r'^#{1,6}\s', line):
                continue

            match = self.ENTRY_RE.search(line)
            if match:
                book = match.group(1)
                page = match.group(2)
                tags_str = match.group(4)
                loc = f"B{book}:P{page}"
                count += 1
                self._entry_count += 1
                book_counts[book] += 1
                page_occurrences[(book, page)].append(f"{file_label}:L{line_num}")

                if expected_book is not None and book != expected_book:
                    book_mismatches[book].append(f"{file_label}:L{line_num} (B{book}:P{page})")

                if re.search(r'(?:^|\s)#(?:\s|$)', line):
                    self.issues.append(LintIssue(
                        level="warning",
                        category="parse",
                        tag="#",
                        message=f"Bare '#' with no tag name on line {line_num} of {file_label}",
                        locations=[f"{file_label}:L{line_num}"]
                    ))

                for tag_match in self.TAG_RE.finditer(tags_str):
                    raw_tag = tag_match.group(1)  # without #
                    normalized = raw_tag.lower()
                    self._tag_occurrences[normalized].append((raw_tag, loc))
                    self._case_variants[normalized][raw_tag].append(loc)
            elif re.search(r'Book\s+\d+', line):
                # Looks like it should be an entry but didn't match
                # A line that doesn't parse never reaches the PDF, so the slide
                # is silently missing from the index. That is data loss, not style.
                self.issues.append(LintIssue(
                    level="error",
                    category="parse",
                    tag="(none)",
                    message=f"Line {line_num} in {file_label} looks like an entry but didn't parse (slide will be MISSING from the index): {line[:80]}...",
                    locations=[f"{file_label}:L{line_num}"]
                ))
            elif re.match(r'^#[\w\-]+', line):
                # Orphan hashtag line broken off from a slide entry (not a '# Heading')
                self.issues.append(LintIssue(
                    level="error",
                    category="parse",
                    tag="(orphan-tags)",
                    message=f"Line {line_num} in {file_label} has orphan tag(s) without a Book/Page prefix: {line[:80]}",
                    locations=[f"{file_label}:L{line_num}"]
                ))

        # Report book-number mismatches (either vs path or mixed book numbers in one file)
        if expected_book is not None:
            for wrong_book, locs in sorted(book_mismatches.items()):
                self.issues.append(LintIssue(
                    level="error",
                    category="book",
                    tag=f"Book {wrong_book} != Book {expected_book}",
                    message=f"{len(locs)} entr{'y' if len(locs) == 1 else 'ies'} in {file_label} labeled 'Book {wrong_book}' instead of 'Book {expected_book}'",
                    locations=locs
                ))
        elif len(book_counts) > 1:
            dominant, _ = book_counts.most_common(1)[0]
            others = ", ".join(f"Book {b} ({c}x)" for b, c in sorted(book_counts.items()) if b != dominant)
            self.issues.append(LintIssue(
                level="error",
                category="book",
                tag=f"mixed-books ({file_label})",
                message=f"{file_label} mixes Book {dominant} ({book_counts[dominant]}x) with {others}",
                locations=[file_label]
            ))

        # Report duplicate page numbers in the same book/file
        for (book, page), locs in sorted(page_occurrences.items()):
            if len(locs) > 1:
                self.issues.append(LintIssue(
                    level="warning",
                    category="page",
                    tag=f"B{book}:P{page}",
                    message=f"Duplicate page entry B{book}:P{page} ({len(locs)}x in {file_label})",
                    locations=locs
                ))

        return count

    def ingest_text(self, text: str, source_name: str = "inline") -> int:
        """Parse raw index text (e.g. from markdown MCP). Returns entry count."""
        self._file_count += 1
        count = 0

        for match in self.ENTRY_RE.finditer(text):
            book = match.group(1)
            page = match.group(2)
            tags_str = match.group(4)
            loc = f"B{book}:P{page}"
            count += 1
            self._entry_count += 1

            for tag_match in self.TAG_RE.finditer(tags_str):
                raw_tag = tag_match.group(1)
                normalized = raw_tag.lower()
                self._tag_occurrences[normalized].append((raw_tag, loc))
                self._case_variants[normalized][raw_tag].append(loc)

        return count

    # ------------------------------------------------------------------
    # Analysis
    # ------------------------------------------------------------------

    def check_all(self):
        """Run all lint checks."""
        self._check_case_consistency()
        self._check_spelling()
        self._check_tag_families()
        self._check_duplicates_near()

    def _check_case_consistency(self):
        """Flag tags that appear in multiple case forms."""
        for normalized, variants in self._case_variants.items():
            if len(variants) > 1:
                forms = []
                all_locs = []
                for form, locs in variants.items():
                    forms.append(f"#{form} ({len(locs)}x)")
                    all_locs.extend(locs[:2])
                self.issues.append(LintIssue(
                    level="warning",
                    category="case",
                    tag=f"#{normalized}",
                    message=f"Multiple case forms: {', '.join(forms)}",
                    locations=all_locs
                ))

    # A word shorter than this is almost always an acronym, not a typo.
    MIN_SPELL_LEN = 5

    def _check_spelling(self):
        """Spellcheck tag word-segments, ranked by how much evidence backs each hit.

        A bare dictionary lookup drowns a technical index in false positives -
        it "corrects" #aes to "as" and #acl to "all". Two extra signals separate
        real typos from domain vocabulary:

          corpus  the word is rare but sits within 2 edits of a word that is
                  common in this same index (#surcata beside #suricata x20)
          shape   the suggestion shares the word's first and last two letters,
                  the signature of a transposition or dropped letter
                  (#secuirty -> security) rather than a different word
                  altogether (#splunk -> "spunk")

        Words backed by a signal are errors; a dictionary guess on its own is
        only a warning. Each misspelling is reported once with every affected
        tag, rather than once per tag.
        """
        counts: Counter = Counter()
        word_tags: Dict[str, Set[str]] = defaultdict(set)
        word_locs: Dict[str, List[str]] = defaultdict(list)

        for normalized, occurrences in self._tag_occurrences.items():
            for seg in normalized.split("-"):
                if seg:
                    counts[seg] += len(occurrences)
                    word_tags[seg].add(normalized)
                    word_locs[seg].extend(loc for _, loc in occurrences)

        # Vocabulary of this corpus, used as ground truth for near-misses.
        vocab = {w: c for w, c in counts.items()
                 if w.isalpha() and len(w) >= self.MIN_SPELL_LEN}

        candidates = [w for w in counts
                      if len(w) >= self.MIN_SPELL_LEN and w.isalpha()
                      and w not in self.allow]

        unknown = set(self._spell.unknown(candidates)) if self._spell else set()

        for word in sorted(candidates):
            known_typo = KNOWN_TYPOS.get(word)
            if known_typo is None and word not in unknown:
                continue

            count = counts[word]

            # Signal: a much more common neighbour inside this same index.
            corpus_hit, corpus_dist = None, 99
            for other, other_count in vocab.items():
                if other == word or abs(len(other) - len(word)) > 2:
                    continue
                if other_count < max(3, count * 3) or other in unknown:
                    continue
                dist = _levenshtein(word, other)
                if dist <= 2 and dist < corpus_dist:
                    corpus_hit, corpus_dist = other, dist

            # Signal: the dictionary's own guess. Only asked for when the
            # cheaper signals came up empty - pyspellchecker builds every
            # candidate within its edit distance, which explodes on long
            # words, and a distance-2 guess at a 12-letter word is noise
            # anyway.
            dict_hit = None
            if self._spell and known_typo is None and corpus_hit is None:
                previous = self._spell.distance
                self._spell.distance = 1 if len(word) > 10 else 2
                try:
                    guess = self._spell.correction(word)
                finally:
                    self._spell.distance = previous
                if guess and guess != word and _levenshtein(word, guess) <= 2:
                    dict_hit = guess

            suggestion = known_typo or corpus_hit or dict_hit
            if suggestion is None:
                continue

            if known_typo:
                level, why = "error", "known typo"
            elif corpus_hit:
                level, why = "error", f"'{corpus_hit}' appears {vocab[corpus_hit]}x in this index"
            elif _shares_shape(word, dict_hit):
                level, why = "error", "looks like a transposed or dropped letter"
            else:
                level, why = "warning", "dictionary suggestion only - may be domain vocabulary"

            tags = sorted(word_tags[word])
            shown = ", ".join("#" + t for t in tags[:3])
            if len(tags) > 3:
                shown += f" (+{len(tags) - 3} more)"

            self.issues.append(LintIssue(
                level=level,
                category="spelling",
                tag=word,
                message=(f"'{word}' -> '{suggestion}' ({why}); "
                         f"{count}x in {len(tags)} tag(s): {shown}"),
                locations=list(dict.fromkeys(word_locs[word]))
            ))

    def _check_tag_families(self):
        """Group tags into families by shared prefix and report large families."""
        all_tags = sorted(self._tag_occurrences.keys())
        families: Dict[str, List[str]] = defaultdict(list)

        for tag in all_tags:
            parts = tag.split("-")
            if len(parts) >= 2:
                prefix = "-".join(parts[:2])
                families[prefix].append(tag)

        for prefix, members in sorted(families.items()):
            if len(members) >= 4:
                # Large family - info level, helps you audit index grouping
                sample_locs = []
                for m in members[:2]:
                    sample_locs.extend([loc for _, loc in self._tag_occurrences[m][:1]])
                self.issues.append(LintIssue(
                    level="info",
                    category="family",
                    tag=f"#{prefix}-*",
                    message=f"{len(members)} tags in family: {', '.join('#' + m for m in members[:6])}{'...' if len(members) > 6 else ''}",
                    locations=sample_locs
                ))

    def _check_duplicates_near(self):
        """Flag tags that differ by only 1-2 characters (likely typos of each other).

        Skips obvious legitimate variants:
          - plurals (#vendor / #vendors, #company / #companies)
          - numeric/letter suffix variants (#soc-1 / #soc-2, #theory-x / #theory-y)
          - negation prefixes (#planned / #unplanned, #freezing / #unfreezing)
        """
        all_tags = sorted(self._tag_occurrences.keys())
        flagged: Set[Tuple[str, str]] = set()

        # Bucket by length so each tag is only compared against the few
        # lengths that could possibly be within 2 edits of it. Comparing
        # every pair is O(n^2) Levenshtein and costs minutes on a large index.
        by_length: Dict[int, List[str]] = defaultdict(list)
        for tag in all_tags:
            by_length[len(tag)].append(tag)

        for t1 in all_tags:
            if len(t1) <= 4:
                continue
            for length in (len(t1), len(t1) + 1, len(t1) + 2):
                for t2 in by_length.get(length, ()):
                    # Same-length pairs would otherwise be visited twice.
                    if length == len(t1) and t2 <= t1:
                        continue
                    pair = (t1, t2)
                    if pair in flagged:
                        continue
                    dist = _levenshtein(t1, t2)
                    if not 1 <= dist <= 2:
                        continue
                    if _is_plural_pair(t1, t2):
                        continue
                    if _is_segment_id_variant(t1, t2):
                        continue
                    if _is_negation_variant(t1, t2):
                        continue
                    flagged.add(pair)
                    locs = [loc for _, loc in self._tag_occurrences[t1][:2]]
                    locs += [loc for _, loc in self._tag_occurrences[t2][:2]]
                    self.issues.append(LintIssue(
                        level="warning",
                        category="near-dup",
                        tag=f"#{t1}",
                        message=f"Very similar to #{t2} (edit distance {dist})",
                        locations=locs
                    ))

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------

    def report(self, show_info: bool = True, errors_only: bool = False) -> str:
        """Generate a human-readable report."""
        lines = []
        lines.append("=" * 90)
        lines.append(f"indxr lint report  |  {self._file_count} file(s)  |  "
                     f"{self._entry_count} entries  |  "
                     f"{len(self._tag_occurrences)} unique tags")
        lines.append("=" * 90)

        errors = [i for i in self.issues if i.level == "error"]
        warnings = [i for i in self.issues if i.level == "warning"]
        infos = [i for i in self.issues if i.level == "info"]

        lines.append(f"\n  {len(errors)} error(s)  |  {len(warnings)} warning(s)  |  {len(infos)} info(s)\n")

        if errors:
            lines.append("-" * 90)
            lines.append("ERRORS (typos and unparseable lines - fix these before generating PDFs)")
            lines.append("-" * 90)
            for issue in sorted(errors, key=lambda i: i.tag):
                lines.append(str(issue))

        if warnings and not errors_only:
            lines.append("")
            lines.append("-" * 90)
            lines.append("WARNINGS (low-confidence spelling, case, near-duplicates)")
            lines.append("-" * 90)
            for issue in sorted(warnings, key=lambda i: (i.category, i.tag)):
                lines.append(str(issue))

        if infos and show_info and not errors_only:
            lines.append("")
            lines.append("-" * 90)
            lines.append("INFO (tag families with 4+ members - review for index readability)")
            lines.append("-" * 90)
            for issue in sorted(infos, key=lambda i: i.tag):
                lines.append(str(issue))

        lines.append("")
        return "\n".join(lines)

    def report_json(self) -> str:
        """Generate a JSON report."""
        data = {
            "summary": {
                "files": self._file_count,
                "entries": self._entry_count,
                "unique_tags": len(self._tag_occurrences),
                "errors": len([i for i in self.issues if i.level == "error"]),
                "warnings": len([i for i in self.issues if i.level == "warning"]),
                "infos": len([i for i in self.issues if i.level == "info"]),
            },
            "issues": [
                {
                    "level": i.level,
                    "category": i.category,
                    "tag": i.tag,
                    "message": i.message,
                    "locations": i.locations,
                }
                for i in self.issues
            ],
        }
        return json.dumps(data, indent=2)


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

_SEGMENT_ID_RE = re.compile(r'^[a-z0-9]{1,3}$')


def _shares_shape(word: str, suggestion: Optional[str]) -> bool:
    """True if suggestion keeps the word's first and last two letters.

    Typos corrupt the middle of a word - a transposition (secuirty/security)
    or a dropped letter (postive/positive) leaves both ends intact. A
    spellchecker reaching for a genuinely different word usually does not
    (splunk/spunk keeps the ends but zscaler/scaler and kibana/cabana do not),
    so this filters a good share of domain vocabulary out of the error tier.
    """
    if not suggestion or len(word) < 6 or len(suggestion) < 6:
        return False
    return word[:2] == suggestion[:2] and word[-2:] == suggestion[-2:]


def _is_plural_pair(t1: str, t2: str) -> bool:
    """True if one tag is the simple plural of the other."""
    short, long = (t1, t2) if len(t1) < len(t2) else (t2, t1)
    if long == short + "s":
        return True
    if long == short + "es":
        return True
    if short.endswith("y") and long == short[:-1] + "ies":
        return True
    return False


def _is_segment_id_variant(t1: str, t2: str) -> bool:
    """True if tags differ only in a single short alphanumeric segment.

    Catches numbered/lettered series like soc-1/soc-2, theory-x/theory-y,
    owasp-top-ten-a4/a5, ssae-16/ssae-18, cmmi-acq/cmmi-dev.
    """
    p1 = t1.split("-")
    p2 = t2.split("-")
    if len(p1) != len(p2):
        return False
    diffs = [(a, b) for a, b in zip(p1, p2) if a != b]
    if len(diffs) != 1:
        return False
    a, b = diffs[0]
    return bool(_SEGMENT_ID_RE.match(a) and _SEGMENT_ID_RE.match(b))


_NEGATION_PREFIXES = ("un", "non", "dis", "in", "im", "anti")


def _is_negation_variant(t1: str, t2: str) -> bool:
    """True if one tag is the other with a negation prefix added to its first segment."""
    short, long = (t1, t2) if len(t1) < len(t2) else (t2, t1)
    s_parts = short.split("-")
    l_parts = long.split("-")
    if len(s_parts) != len(l_parts) or s_parts[1:] != l_parts[1:]:
        return False
    for prefix in _NEGATION_PREFIXES:
        if l_parts[0] == prefix + s_parts[0]:
            return True
    return False


def _levenshtein(s1: str, s2: str) -> int:
    """Simple Levenshtein distance."""
    if len(s1) < len(s2):
        return _levenshtein(s2, s1)
    if len(s2) == 0:
        return len(s1)
    prev_row = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        curr_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = prev_row[j + 1] + 1
            deletions = curr_row[j] + 1
            substitutions = prev_row[j] + (c1 != c2)
            curr_row.append(min(insertions, deletions, substitutions))
        prev_row = curr_row
    return prev_row[-1]
