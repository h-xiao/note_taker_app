import { useMemo, useState } from "react";

function normalizeText(value) {
  return (value || "").trim().toLowerCase();
}

export default function CompanyCombobox({
  idPrefix,
  value,
  onChange,
  companies,
  loading = false,
  error = "",
  placeholder = "Search company..."
}) {
  const [isOpen, setIsOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);

  const query = value.inputValue || "";
  const normalizedQuery = normalizeText(query);

  const filteredCompanies = useMemo(() => {
    if (!normalizedQuery) return companies;
    return companies.filter((company) => normalizeText(company.name).includes(normalizedQuery));
  }, [companies, normalizedQuery]);

  const hasExactMatch = useMemo(
    () => companies.some((company) => normalizeText(company.name) === normalizedQuery),
    [companies, normalizedQuery]
  );

  const options = useMemo(() => {
    const list = [];
    if (normalizedQuery && !hasExactMatch) {
      list.push({
        type: "add",
        key: `add-${normalizedQuery}`,
        label: `Add "${query.trim()}"`,
        companyName: query.trim()
      });
    }

    filteredCompanies.forEach((company) => {
      list.push({
        type: "company",
        key: `company-${company.id}`,
        company
      });
    });

    return list;
  }, [filteredCompanies, hasExactMatch, normalizedQuery, query]);

  function applySelection(option) {
    if (!option) return;
    if (option.type === "company") {
      onChange({
        inputValue: option.company.name,
        selectedCompany: option.company,
        isNew: false
      });
    } else {
      onChange({
        inputValue: option.companyName,
        selectedCompany: null,
        isNew: true
      });
    }
    setIsOpen(false);
    setActiveIndex(-1);
  }

  function handleInputChange(nextValue) {
    onChange({
      inputValue: nextValue,
      selectedCompany: null,
      isNew: false
    });
    setIsOpen(true);
    setActiveIndex(-1);
  }

  function handleBlur() {
    setTimeout(() => {
      setIsOpen(false);
      setActiveIndex(-1);
    }, 120);
  }

  function handleKeyDown(event) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setIsOpen(true);
      if (options.length > 0) {
        setActiveIndex((prev) => (prev + 1 + options.length) % options.length);
      }
      return;
    }

    if (event.key === "ArrowUp") {
      event.preventDefault();
      setIsOpen(true);
      if (options.length > 0) {
        setActiveIndex((prev) => (prev - 1 + options.length) % options.length);
      }
      return;
    }

    if (event.key === "Enter" && isOpen) {
      if (options.length === 0) return;
      event.preventDefault();
      const selectedOption = options[activeIndex >= 0 ? activeIndex : 0];
      applySelection(selectedOption);
      return;
    }

    if (event.key === "Escape") {
      setIsOpen(false);
      setActiveIndex(-1);
    }
  }

  return (
    <>
      <div className="combobox">
        <input
          id={`${idPrefix}-input`}
          type="text"
          value={query}
          onChange={(event) => handleInputChange(event.target.value)}
          onFocus={() => setIsOpen(true)}
          onBlur={handleBlur}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          autoComplete="off"
          role="combobox"
          aria-expanded={isOpen}
          aria-controls={`${idPrefix}-listbox`}
          aria-autocomplete="list"
        />

        {isOpen ? (
          <ul className="combobox-menu" id={`${idPrefix}-listbox`} role="listbox">
            {options.length === 0 && !loading ? (
              <li className="combobox-empty" role="option" aria-disabled="true">
                No matching companies
              </li>
            ) : null}

            {options.map((option, index) => (
              <li
                key={option.key}
                role="option"
                aria-selected={activeIndex === index}
                className={[
                  "combobox-option",
                  activeIndex === index ? "active" : "",
                  option.type === "add" ? "add" : ""
                ]
                  .filter(Boolean)
                  .join(" ")}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => applySelection(option)}
              >
                {option.type === "company" ? option.company.name : option.label}
              </li>
            ))}
          </ul>
        ) : null}
      </div>

      {loading ? <p className="combobox-meta">Loading companies...</p> : null}
      {error ? <p className="combobox-meta combobox-error">{error}</p> : null}
    </>
  );
}

