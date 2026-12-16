package com.ailearn.aidemo.tools;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.stereotype.Component;

/**
 * 计算器工具：对数学表达式求值。
 *
 * 为什么不用 SpEL / 脚本引擎？模型给出的表达式本质上是「外部输入」，
 * 直接交给能执行任意代码的表达式引擎有注入风险；这里手写一个只支持
 * 数字、+ - * /、括号、小数 的四则运算解析器，安全且足够演示。
 *
 * 语法（递归下降，优先级从低到高）：
 *   expr   := term (('+' | '-') term)*
 *   term   := factor (('*' | '/') factor)*
 *   factor := number | '(' expr ')' | '-' factor
 */
@Component
public class CalculatorTools {

    private static final Logger log = LoggerFactory.getLogger(CalculatorTools.class);

    @Tool(description = "计算数学表达式，支持加减乘除、小数和括号，例如 2*3+2 或 12*(7+3)")
    public String calculate(
            @ToolParam(description = "要计算的数学表达式，只包含数字、+ - * / 和括号，例如 12*(7+3)") String expression) {
        log.info("[tool] calculate 被调用, expression={}", expression);
        try {
            double value = new Parser(expression).parse();
            // 整数就输出成整数形式，避免 "14.0" 这种不自然的展示
            String result = (value == Math.rint(value) && !Double.isInfinite(value))
                    ? String.valueOf((long) value)
                    : String.valueOf(value);
            log.info("[tool] calculate 返回: {}", result);
            return result;
        } catch (Exception e) {
            // 工具出错不要把异常抛给框架中断流程，返回错误文本让模型自己决定怎么回复用户
            String msg = "表达式解析失败: " + e.getMessage();
            log.warn("[tool] calculate 失败: {}", msg);
            return msg;
        }
    }

    /** 极简四则运算解析器，只在这个类内部使用 */
    private static final class Parser {
        private final String s;
        private int pos;

        Parser(String s) {
            // 允许模型/用户传空格，也可以传全角的括号做一次简单归一化
            this.s = s == null ? "" : s.replace("（", "(").replace("）", ")").replace("×", "*").replace("÷", "/");
        }

        double parse() {
            double v = expr();
            skipSpaces();
            if (pos < s.length()) {
                throw new IllegalArgumentException("无法解析位置 " + pos + " 的字符: '" + s.charAt(pos) + "'");
            }
            return v;
        }

        private double expr() {
            double v = term();
            while (true) {
                skipSpaces();
                if (match('+')) {
                    v += term();
                } else if (match('-')) {
                    v -= term();
                } else {
                    return v;
                }
            }
        }

        private double term() {
            double v = factor();
            while (true) {
                skipSpaces();
                if (match('*')) {
                    v *= factor();
                } else if (match('/')) {
                    double d = factor();
                    if (d == 0) {
                        throw new ArithmeticException("除数不能为 0");
                    }
                    v /= d;
                } else {
                    return v;
                }
            }
        }

        private double factor() {
            skipSpaces();
            if (match('-')) {
                return -factor();
            }
            if (match('+')) {
                return factor();
            }
            if (match('(')) {
                double v = expr();
                skipSpaces();
                if (!match(')')) {
                    throw new IllegalArgumentException("缺少右括号");
                }
                return v;
            }
            return number();
        }

        private double number() {
            skipSpaces();
            int start = pos;
            while (pos < s.length() && (Character.isDigit(s.charAt(pos)) || s.charAt(pos) == '.')) {
                pos++;
            }
            if (start == pos) {
                throw new IllegalArgumentException("此处需要一个数字");
            }
            return Double.parseDouble(s.substring(start, pos));
        }

        private boolean match(char c) {
            if (pos < s.length() && s.charAt(pos) == c) {
                pos++;
                return true;
            }
            return false;
        }

        private void skipSpaces() {
            while (pos < s.length() && Character.isWhitespace(s.charAt(pos))) {
                pos++;
            }
        }
    }
}