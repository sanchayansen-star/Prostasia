// Prostasia policy set. Cedar is deny-by-default and a forbid always beats a permit.
// Every tool call an agent makes, and every customer-impacting action a colleague approves,
// is evaluated here by the gateway before anything runs.

// ---------------------------------------------------------------- kill switch (P5)
@id("P5-kill-l3")
forbid (principal, action, resource) when { context.kill_level >= 3 };

@id("P5-quarantine-l2")
forbid (principal in Prostasia::Group::"agents", action, resource)
when { context.agent_quarantined };

// ---------------------------------------------------------------- agents never execute (P1)
@id("P1-agents-never-execute")
forbid (
  principal in Prostasia::Group::"agents",
  action in Prostasia::Action::"customer_impacting",
  resource
);

// ---------------------------------------------------------------- token binding (P2)
@id("P2-token-bound-to-agent-and-case")
forbid (principal in Prostasia::Group::"agents", action, resource is Prostasia::Case)
unless {
  context.token_valid &&
  context.token.agent_id == principal.agent_id &&
  context.token.case_id == resource.case_id
};

// ---------------------------------------------------------------- canaries (RC-14)
@id("RC14-canary")
forbid (principal, action, resource is Prostasia::Case) when { resource.is_canary };

// ---------------------------------------------------------------- capability envelopes
@id("ENV-A1-intake")
permit (
  principal == Prostasia::Agent::"A1",
  action in [Prostasia::Action::"read_case", Prostasia::Action::"set_priority",
             Prostasia::Action::"open_task", Prostasia::Action::"propose_action"],
  resource is Prostasia::Case
);

@id("ENV-A3-verifier")
permit (
  principal == Prostasia::Agent::"A3",
  action in [Prostasia::Action::"read_case", Prostasia::Action::"read_customer",
             Prostasia::Action::"opg_view_lpa", Prostasia::Action::"probate_check",
             Prostasia::Action::"dns_lookup", Prostasia::Action::"search_policy",
             Prostasia::Action::"propose_action"],
  resource is Prostasia::Case
);

@id("ENV-A4-entitlement")
permit (
  principal == Prostasia::Agent::"A4",
  action in [Prostasia::Action::"read_case", Prostasia::Action::"read_customer",
             Prostasia::Action::"read_accounts", Prostasia::Action::"read_payee",
             Prostasia::Action::"evaluate_rules",
             Prostasia::Action::"search_policy", Prostasia::Action::"propose_action"],
  resource is Prostasia::Case
);

@id("ENV-A5-safeguarding")
permit (
  principal == Prostasia::Agent::"A5",
  action in [Prostasia::Action::"read_case", Prostasia::Action::"graph_query",
             Prostasia::Action::"raise_flag", Prostasia::Action::"propose_action"],
  resource is Prostasia::Case
);

@id("ENV-A6-communications")
permit (
  principal == Prostasia::Agent::"A6",
  action in [Prostasia::Action::"read_case", Prostasia::Action::"read_customer",
             Prostasia::Action::"read_needs_adjustments",
             Prostasia::Action::"search_policy", Prostasia::Action::"draft_letter",
             Prostasia::Action::"propose_action"],
  resource is Prostasia::Case
);

@id("ENV-A7-needs-steward")
permit (
  principal == Prostasia::Agent::"A7",
  action in [Prostasia::Action::"read_case", Prostasia::Action::"read_needs_full",
             Prostasia::Action::"propose_action"],
  resource is Prostasia::Case
);

// T2 internal, reversible actions run automatically within rate limits (gateway enforces rates)
@id("T2-internal")
permit (
  principal in Prostasia::Group::"agents",
  action in [Prostasia::Action::"refer_fraud", Prostasia::Action::"refer_safeguarding",
             Prostasia::Action::"open_specialist_task"],
  resource is Prostasia::Case
);

// ---------------------------------------------------------------- colleagues (maker-checker) (P4)
@id("P4-colleague-executes-approved")
permit (
  principal is Prostasia::Colleague,
  action in Prostasia::Action::"customer_impacting",
  resource is Prostasia::Case
) when {
  ["specialist", "team_leader"].contains(principal.role) &&
  context.approval_recorded &&
  ( (context.amount_pence <= 1000000 && !resource.safeguarding_flag) ||
    (context.second_approver_id != "" &&
     context.second_approver_id != principal.colleague_id &&
     context.second_approver_role == "team_leader") )
};

@id("P4-release-needs-verified-authority")
forbid (principal, action == Prostasia::Action::"release_funds", resource is Prostasia::Case)
unless { resource.authority_status == "VERIFIED" };

@id("P4-register-needs-verified-authority")
forbid (principal, action == Prostasia::Action::"register_attorney", resource is Prostasia::Case)
unless { resource.authority_status == "VERIFIED" };

@id("P4-essential-payment-cap")
forbid (principal, action == Prostasia::Action::"make_essential_payment", resource)
when { context.amount_pence > 750000 || !context.payee_is_supplier };
