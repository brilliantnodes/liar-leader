llm.exec_prompt_template_transform = function(args)
	lib.log{level = "debug", message = "exec_prompt_template_transform", args = args}

	my_data = {
		EqComparative = { template_id = "eq_comparative", format = "bool" },
		EqNonComparativeValidator = { template_id = "eq_non_comparative_validator", format = "bool" },
		EqNonComparativeLeader = { template_id = "eq_non_comparative_leader", format = "text" },
	}

	my_data = my_data[args.template]
	local my_template = llm.rs.templates[my_data.template_id]

	args.template = nil
	local vars = args

	local as_user_text = my_template.user
	for key, val in pairs(vars) do
		local val_escaped = string.gsub(val, "%%", "%%%%")
		as_user_text = string.gsub(as_user_text, "#{" .. key .. "}", val_escaped)
	end

	local format = my_data.format

	local mapped_prompt = {
		system_message = my_template.system,
		user_message = as_user_text,
		temperature = 0.7,
		images = {},
		max_tokens = MAX_OUTPUT_TOKENS,
		use_max_completion_tokens = false,
	}

	return {
		prompt = mapped_prompt,
		format = format
	}
end

