package com.ailearn.aidemo.tools;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.stereotype.Component;

/**
 * 天气查询工具（演示用，返回假数据）。
 *
 * 对照 labs/04-tool-calling：
 *   - 手写版：自己在 Python 里写一份 JSON Schema（name/description/parameters），
 *     模型返回 tool_calls 后，再按函数名 if/else 找到对应的 Python 函数执行；
 *   - Spring AI：在 Java 方法上加 @Tool 注解即可。框架会扫描方法、参数、注解，
 *     自动生成给模型看的 JSON Schema，并在模型要求调用时通过反射执行这个方法。
 *
 * 注意：@Tool / @ToolParam 的 description 是写给「模型」看的，不是写给人看的，
 * 描述写得越清楚，模型越不容易调错工具、传错参数。
 */
@Component
public class WeatherTools {

    private static final Logger log = LoggerFactory.getLogger(WeatherTools.class);

    @Tool(description = "查询指定城市的当前天气，返回天气状况和温度")
    public String getWeather(
            @ToolParam(description = "城市名称，例如：成都、自贡") String city) {
        // 这一步日志很重要：能在控制台看到模型确实调用了工具、传了什么参数（自测/排查用）
        log.info("[tool] getWeather 被调用, city={}", city);

        // 演示用假数据，真实项目里这里会去调天气 API 或查数据库
        String result = switch (city) {
            case "成都" -> "成都：多云，18°C，微风";
            case "自贡" -> "自贡：小雨，16°C，东北风 2 级";
            default -> "未查询到「" + city + "」的天气数据（演示工具仅支持成都、自贡）";
        };

        log.info("[tool] getWeather 返回: {}", result);
        return result;
    }
}